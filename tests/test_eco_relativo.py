from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from src.extraction.extractor import extrair_pdf


def _criar_eco_colunar(caminho: Path) -> None:
    pdf = canvas.Canvas(str(caminho), pagesize=A4)
    pdf.setFont("Helvetica", 9)
    linhas = [
        (40, 800, "Nome do paciente"),
        (145, 800, "PACIENTE-TESTE"),
        (280, 800, "Responsável"),
        (360, 800, "TUTOR-TESTE"),
        (40, 780, "Espécie"),
        (100, 780, "Canina"),
        (280, 780, "Médico (a) Veterinário (a) Solicitante"),
        (515, 780, "VET-TESTE"),
        (40, 760, "Raça"),
        (100, 760, "RAÇA-TESTE"),
        (280, 760, "Clínica"),
        (335, 760, "CLÍNICA-TESTE"),
        (40, 740, "Idade"),
        (100, 740, "8 anos"),
        (280, 740, "Data do exame"),
        (355, 740, "01/01/2025"),
        (40, 720, "Sexo"),
        (100, 720, "F"),
        (280, 720, "Peso"),
        (335, 720, "8,5 kg"),
        (40, 680, "Laudo Ecocardiográfico"),
        (40, 640, "ANÁLISES - MODO M E B"),
        (40, 620, "Peso normalizado  8,5 kg"),
    ]
    for x, y, texto in linhas:
        pdf.drawString(x, y, texto)
    pdf.showPage()
    pdf.drawString(40, 800, "Peso")
    pdf.drawString(100, 800, "9,5 kg")
    pdf.save()


def test_identificacao_colunar_sem_titulo_e_limitada_ao_cabecalho(tmp_path: Path):
    caminho = tmp_path / "eco_ficticio.pdf"
    _criar_eco_colunar(caminho)

    campos = extrair_pdf(caminho)

    for nome in (
        "nome_paciente", "especie", "raca", "idade", "sexo", "responsavel",
        "veterinario_solicitante", "clinica", "data_exame",
    ):
        assert campos[nome].status == "ok", nome
        assert campos[nome].pagina == 1
    assert (campos["peso"].status, campos["peso"].pagina) == ("ok", 1)
