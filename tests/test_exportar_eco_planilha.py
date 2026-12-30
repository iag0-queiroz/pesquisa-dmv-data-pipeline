from pathlib import Path

from openpyxl import Workbook, load_workbook
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from src.config import carregar_layout_por_tipo
from scripts.exportar_eco_planilha import (
    ABA_ANIMAIS,
    ABA_AVALIACOES,
    ABA_EXTRACAO,
    COLUNAS_AVALIACAO,
    exportar_eco,
)


def _criar_modelo(caminho: Path) -> None:
    livro = Workbook()
    animais = livro.active
    animais.title = ABA_ANIMAIS
    for coluna, nome in enumerate(
        ("ID animal", "Data primeiro atendimento", "Idade", "Sexo", "Raca",
         "Peso", "DMV diagnostico", "Estagio ACVIM", "Historico clinico resumo"),
        1,
    ):
        animais.cell(2, coluna, nome)
    avaliacoes = livro.create_sheet(ABA_AVALIACOES)
    for coluna, nome in enumerate(COLUNAS_AVALIACAO, 1):
        avaliacoes.cell(4, coluna, nome)
    avaliacoes["A5"] = "DADO-PRIVADO-DO-MODELO"
    livro.save(caminho)


def _criar_eco(caminho: Path) -> None:
    pdf = canvas.Canvas(str(caminho), pagesize=A4)
    pdf.setFont("Helvetica", 9)
    linhas = [
        (40, 800, "Laudo Ecocardiográfico"),
        (40, 780, "Nome do paciente: PACIENTE-TESTE-NAO-EXPORTAR"),
        (40, 760, "Data do exame: 01/01/2025"),
        (40, 720, "ANÁLISES - MODO M E B"),
        (40, 700, "Diâmetro átrio esquerdo  1,2 cm"),
        (40, 680, "Relação átrio esquerdo/aorta  1,3"),
        (40, 640, "IMPRESSÃO DIAGNÓSTICA:"),
        (40, 620, "Descrição fictícia de teste."),
    ]
    for x, y, texto in linhas:
        pdf.drawString(x, y, texto)
    pdf.save()


def test_exporta_tabela_do_modelo_sem_copiar_dados_e_sem_inferir_id(tmp_path: Path):
    modelo = tmp_path / "modelo.xlsx"
    entrada = tmp_path / "eco"
    entrada.mkdir()
    pdf = entrada / "eco_ficticio.pdf"
    saida = tmp_path / "saida" / "eco.xlsx"
    _criar_modelo(modelo)
    _criar_eco(pdf)
    (entrada / "duplicado.pdf").write_bytes(pdf.read_bytes())

    resumo = exportar_eco(entrada, modelo, saida)

    assert resumo == {
        "documentos": 1,
        "duplicados": 1,
        "falhas": 0,
        "campos_por_documento": len(carregar_layout_por_tipo("eco")["campos"]),
    }
    livro = load_workbook(saida, data_only=True)
    assert livro.sheetnames == [ABA_ANIMAIS, ABA_AVALIACOES, ABA_EXTRACAO]
    avaliacoes = livro[ABA_AVALIACOES]
    linha = {
        avaliacoes.cell(4, coluna).value: avaliacoes.cell(5, coluna).value
        for coluna in range(1, avaliacoes.max_column + 1)
    }
    assert str(linha["ID avaliacao"]).startswith("ECO-")
    assert linha["ID animal"] is None
    assert linha["Data avaliacao"] == "01/01/2025"
    assert linha["ECO realizado"] == "Sim"
    assert linha["AE Ao"] == 1.3
    assert linha["AE dimensao"] == 1.2
    assert linha["VE dimensao"] is None
    assert linha["Funcao ventricular"] is None
    assert avaliacoes.freeze_panes == "A5"
    assert len(avaliacoes.tables) == 1
    assert livro[ABA_ANIMAIS].max_row == 2

    extracao = livro[ABA_EXTRACAO]
    detalhes = list(extracao.iter_rows(min_row=2, values_only=True))
    paciente = next(linha for linha in detalhes if linha[1] == "nome_paciente")
    assert paciente[2] is None
    conteudo = "\n".join(
        str(celula.value)
        for planilha in livro.worksheets
        for linha in planilha.iter_rows()
        for celula in linha
        if celula.value is not None
    )
    assert "PACIENTE-TESTE-NAO-EXPORTAR" not in conteudo
    assert "DADO-PRIVADO-DO-MODELO" not in conteudo
