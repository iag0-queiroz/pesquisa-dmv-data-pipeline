from pathlib import Path
import sqlite3

from openpyxl import load_workbook
from reportlab.pdfgen import canvas

from src.config import carregar_layout_por_tipo
from src.database.animal_key import conectar, obter_ou_criar_animal_id
from src.extraction.extractor import extrair_campos
from src.ingestion.batch import processar_pasta
from src.normalization.normalize import normalizar_documento, pendencias_obrigatorias


def test_identificador_local_tem_id_estavel_e_distinto(tmp_path: Path):
    conn = conectar(tmp_path / "chave_ficticia.db")
    try:
        primeiro = obter_ou_criar_animal_id(conn, "FICTICIO-01")
        repetido = obter_ou_criar_animal_id(conn, "ficticio-01")
        outro = obter_ou_criar_animal_id(conn, "FICTICIO-02")
        assert primeiro == repetido
        assert primeiro != outro
        assert all(valor.startswith("DVM") and len(valor) == 9
                   for valor in (primeiro, outro))
    finally:
        conn.close()


def test_pendencia_de_campo_obrigatorio_e_preservada():
    layout = {"campos": {
        "identificador": {"rotulos": ["Código"], "tipo": "texto", "obrigatorio": True},
    }}
    brutos = extrair_campos(["Outro campo: vazio"], layout, "ficticio.pdf")
    normas = normalizar_documento(brutos, layout)
    assert [campo for campo, _ in pendencias_obrigatorias(normas, layout)] == [
        "identificador"]


def test_conversao_de_unidade_inclui_extracao_e_normalizacao():
    layout = {"campos": {
        "medida": {
            "rotulos": ["Medida"], "tipo": "numero",
            "unidade_canonica": "mm", "unidades": {"mm": 1, "cm": 10},
            "unidade_obrigatoria": True,
        },
    }}
    brutos = extrair_campos(["Medida: 2,8 cm"], layout, "ficticio.pdf")
    medida = normalizar_documento(brutos, layout)["medida"]
    assert (medida.valor, medida.unidade, medida.status) == (28.0, "mm", "ok")


def test_ordem_das_secoes_nao_altera_campos_do_eco():
    layout = carregar_layout_por_tipo("eco")
    identificacao = "Identificação\nPeso: 8,5 kg\nIdade: 8 anos"
    medidas = "ANÁLISES - MODO M E B\nDiâmetro da aorta  0,9 cm"
    primeiro = extrair_campos([identificacao + "\n" + medidas], layout, "ficticio.pdf")
    segundo = extrair_campos([medidas + "\n" + identificacao], layout, "ficticio.pdf")
    for campo in ("peso", "idade", "diametro_aorta"):
        assert (primeiro[campo].raw, primeiro[campo].status) == (
            segundo[campo].raw, segundo[campo].status)


def test_lote_com_identificador_explicito_preserva_ids_sem_expor_chave(tmp_path: Path):
    entrada = tmp_path / "entrada"
    entrada.mkdir()
    for numero in (1, 2):
        pdf = canvas.Canvas(str(entrada / f"ficticio-{numero}.pdf"))
        pdf.drawString(40, 750, f"Código: FIC-TESTE-0{numero}")
        pdf.save()
    layout = {
        "tipo_documento": "teste",
        "identificador": "ficha",
        "campos": {
            "ficha": {"rotulos": ["Código"], "tipo": "texto", "obrigatorio": True},
        },
    }
    saida = tmp_path / "saida"
    chave = tmp_path / "chave" / "chave.db"
    primeiro = processar_pasta(entrada, saida, chave, layout=layout)
    with sqlite3.connect(saida / "pesquisa.db") as conn:
        ids = [row[0] for row in conn.execute(
            "select animal_id from documentos order by arquivo")]
        assert conn.execute("select count(*) from campos where campo='ficha'").fetchone()[0] == 0
    segundo = processar_pasta(entrada, saida, chave, layout=layout)
    with sqlite3.connect(saida / "pesquisa.db") as conn:
        ids_reprocessados = [row[0] for row in conn.execute(
            "select animal_id from documentos order by arquivo")]
    assert primeiro["processados"] == 2 and segundo["ja_processados_antes"] == 2
    assert len(set(ids)) == 2 and ids == ids_reprocessados
    assert all(animal_id.startswith("DVM") and len(animal_id) == 9 for animal_id in ids)
    assert "FIC-TESTE" not in (saida / "dados_dmv.csv").read_text(encoding="utf-8")
    assert "FIC-TESTE" not in (saida / "processamento.log").read_text(encoding="utf-8")
    wb = load_workbook(saida / "dados_dmv.xlsx")
    assert all("FIC-TESTE" not in str(c.value)
               for ws in wb for row in ws for c in row)
