import shutil
import sqlite3
from pathlib import Path

from openpyxl import load_workbook
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from src.config import carregar_layout
from src.extraction.extractor import extrair_pdf
from src.ingestion.batch import processar_pasta
from src.normalization.normalize import normalizar_documento

LAYOUT = carregar_layout()
CASOS_ECO = {
    "eco_ok_01.pdf": ["8,5 kg"],
    "eco_ok_02.pdf": ["8.5kg"],
    "eco_ausente.pdf": ["kg"],
    "eco_ambiguo.pdf": ["8 kg", "9 kg"],
    "eco_sem_peso.pdf": [],
}


def _escrever_eco(caminho: Path, pesos: list[str], variante: str) -> None:
    linhas = [
        "Laudo Ecocardiográfico",
        "Identificação",
        "Nome do paciente: PACIENTE-TESTE",
        "Responsável: RESPONSAVEL-TESTE",
        *(f"Peso: {peso}" for peso in pesos),
        "ANÁLISES - MODO M E B",
        "Diâmetro da aorta  0,9 cm",
        "ANÁLISES - MODO DOPPLER",
        "Velocidade máxima do fluxo aórtico 120 cm/s",
        f"Marcador de teste {variante}",
    ]
    pdf = canvas.Canvas(str(caminho), pagesize=A4)
    y = 800
    for linha in linhas:
        pdf.drawString(40, y, linha)
        y -= 18
    pdf.save()


def _pasta(tmp_path: Path) -> Path:
    ent = tmp_path / "entrada"
    ent.mkdir()
    for nome, pesos in CASOS_ECO.items():
        _escrever_eco(ent / nome, pesos, nome)
    shutil.copyfile(ent / "eco_ok_01.pdf", ent / "copia_do_01.pdf")
    (ent / "corrompido.pdf").write_bytes(b"PDF ficticio invalido")
    pdf = canvas.Canvas(str(ent / "sem_texto.pdf"), pagesize=A4)
    pdf.showPage()
    pdf.save()
    return ent


def test_extracao_eco_normaliza_medidas_e_preserva_status(tmp_path: Path):
    pdfs = []
    for nome, pesos in CASOS_ECO.items():
        caminho = tmp_path / nome
        _escrever_eco(caminho, pesos, nome)
        pdfs.append(caminho)

    resultados = [
        normalizar_documento(extrair_pdf(caminho, LAYOUT), LAYOUT)
        for caminho in pdfs
    ]
    assert resultados[0]["peso"].valor == 8.5
    assert resultados[0]["peso"].unidade == "kg"
    assert resultados[1]["peso"].valor == 8.5
    assert resultados[2]["peso"].status == "ausente"
    assert resultados[3]["peso"].status == "ambiguo"
    assert resultados[4]["peso"].status == "nao_encontrado"
    assert all("ficha" not in resultado for resultado in resultados)


def test_lote_tolerante_a_falhas_e_relatorio(tmp_path: Path):
    ent = _pasta(tmp_path)
    r = processar_pasta(ent, tmp_path / "saida", tmp_path / "chave" / "chave.db")
    assert r["processados"] == 5
    assert r["duplicados_na_pasta"] == 1
    assert r["falhas"] == 2
    assert r["linhas_validas"] == 0 and r["linhas_com_pendencia"] == 5
    assert (tmp_path / "saida" / "relatorio_qualidade.json").exists()


def test_reprocessar_nao_duplica(tmp_path: Path):
    ent, saida, chave = _pasta(tmp_path), tmp_path / "saida", tmp_path / "chave" / "chave.db"
    processar_pasta(ent, saida, chave)
    antes = _contagens(saida)
    r2 = processar_pasta(ent, saida, chave)
    assert r2["processados"] == 0 and r2["ja_processados_antes"] == 5
    assert _contagens(saida) == antes


def _contagens(saida: Path):
    c = sqlite3.connect(saida / "pesquisa.db")
    return (c.execute("select count(*) from documentos").fetchone()[0],
            c.execute("select count(*) from campos").fetchone()[0])


def test_eco_sem_numero_de_ficha_nao_gera_animal_id(tmp_path: Path):
    ent, saida, chave = _pasta(tmp_path), tmp_path / "saida", tmp_path / "chave" / "chave.db"
    processar_pasta(ent, saida, chave)
    ids = [r[0] for r in sqlite3.connect(saida / "pesquisa.db")
           .execute("select animal_id from documentos")]
    assert ids == [None] * 5


def test_campos_de_identificacao_nao_sao_persistidos_no_banco_de_pesquisa(tmp_path: Path):
    ent, saida, chave = _pasta(tmp_path), tmp_path / "saida", tmp_path / "chave" / "chave.db"
    processar_pasta(ent, saida, chave)
    c = sqlite3.connect(saida / "pesquisa.db")
    campos = {r[0] for r in c.execute("select distinct campo from campos")}
    assert "ficha" not in campos
    assert "nome_paciente" not in campos and "responsavel" not in campos
    csv = (saida / "dados_dmv.csv").read_text(encoding="utf-8")
    assert "PACIENTE-TESTE" not in csv and "RESPONSAVEL-TESTE" not in csv


def test_xlsx_tem_destaque_e_aba_revisao(tmp_path: Path):
    ent, saida, chave = _pasta(tmp_path), tmp_path / "saida", tmp_path / "chave" / "chave.db"
    processar_pasta(ent, saida, chave)
    wb = load_workbook(saida / "dados_dmv.xlsx")
    assert wb.sheetnames == ["Dados", "Revisão"]
    revisao = list(wb["Revisão"].iter_rows(min_row=2, values_only=True))
    status = {(r[0], r[2]): r[4] for r in revisao}
    assert status[("eco_ausente.pdf", "peso")] == "ausente"
    assert status[("eco_ambiguo.pdf", "peso")] == "ambiguo"
    cores = {c.fill.fgColor.rgb for row in wb["Dados"].iter_rows(min_row=2) for c in row}
    assert any(x.endswith("FFF2CC") for x in cores)
