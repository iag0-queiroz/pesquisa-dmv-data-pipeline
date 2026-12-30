from pathlib import Path
import unicodedata

import pytest
from reportlab.pdfgen import canvas

from src.config import carregar_layout_por_tipo, detectar_tipo_documento
from src.extraction.extractor import extrair_campos, extrair_pdf


def test_ecg_rotulos_empilhados_nao_recebem_valor_de_linha_vizinha(tmp_path: Path):
    caminho = tmp_path / "ecg.pdf"
    pdf = canvas.Canvas(str(caminho))
    pdf.setFont("Helvetica", 6)
    for x, y, texto in [
        (40, 800, "ECGDeltaVet"), (40, 780, "LAUDO"),
        (40, 760, "DADOS DO ANIMAL"),
        (40, 700, "Idade:"), (40, 694, "Peso:"),
        (40, 688, "Sexo:"), (40, 682, "Espécie:"),
        (150, 685, "Canina"), (150, 691, "F"),
        (150, 697, "8 kg e 250 gramas"), (150, 703, "8 anos e 2 meses"),
        (40, 650, "SEGMENTOS"),
    ]:
        pdf.drawString(x, y, texto)
    pdf.save()
    resultados = extrair_pdf(caminho)
    for campo in ("idade", "peso", "sexo", "especie"):
        assert resultados[campo].status == "ambiguo", (campo, resultados[campo].status)
        assert resultados[campo].motivo


def test_valvas_sao_escopadas_e_preservam_linhas_de_continuacao():
    layout = carregar_layout_por_tipo("eco")
    resultados = extrair_campos([
        "CÂMARAS ESQUERDAS:\nMitral: FORA-TESTE\n"
        "VALVAS:\nMitral: MITRAL-TESTE\ncontinuação mitral\n"
        "Tricúspide: TRICUSPIDE-TESTE\nAórtica: AORTICA-TESTE\n"
        "Pulmonar: PULMONAR-TESTE\n"
        "OUTROS:\nMitral: FORA-TESTE"
    ], layout, "ficticio.pdf")
    assert resultados["valva_mitral"].raw == "MITRAL-TESTE\ncontinuação mitral"
    assert resultados["valva_tricuspide"].raw == "TRICUSPIDE-TESTE"
    assert resultados["valva_aortica"].raw == "AORTICA-TESTE"
    assert resultados["valva_pulmonar"].raw == "PULMONAR-TESTE"


@pytest.mark.parametrize("acentos", [True, False])
def test_medidas_com_rotulos_quebrados_e_acentuacao(acentos: bool):
    layout = carregar_layout_por_tipo("eco")
    texto = (
        "ANÁLISES - MODO M E B\n"
        "Parede livre do ventrículo esquerdo\n"
        "diástole  0,7 cm\n"
        "Fração de ejeção  69 % (Simpson)\n"
        "Diâmetro interno do ventrículo esquerdo\n"
        "normalizado pelo peso\n"
        "Separação Septal no Ponto E  0,3 cm\n"
    )
    if not acentos:
        from src.extraction.extractor import dobrar
        texto = dobrar(texto)
    r = extrair_campos([texto], layout, "ficticio.pdf")
    assert (r["parede_livre_ve_diastole"].status, r["parede_livre_ve_diastole"].raw) == ("ok", "0,7")
    assert r["fracao_ejecao"].status == "ok"
    assert r["diametro_ve_normalizado_peso"].status == "ausente"
    assert r["separacao_septal_ponto_e"].status == "ok"


def test_requisicao_extrai_identidade_local_sem_exames_solicitados():
    layout = carregar_layout_por_tipo("requisicao")
    texto = ("Impresso em: 01/01/2025\nAnimal: COD-TESTE-01 - ANIMAL-TESTE\n"
             "Responsável: TUTOR-TESTE\nExames solicitados: ECG ECO RTX\n")
    assert detectar_tipo_documento([texto]) == "requisicao"
    r = extrair_campos([texto], layout, "ficticio.pdf")
    assert set(r) == {
        "codigo_animal", "nome_animal_vinculo", "tutor_vinculo",
        "peso", "especie", "sexo", "raca", "idade",
    }
    assert r["codigo_animal"].raw == "COD-TESTE-01"
    assert r["nome_animal_vinculo"].raw == "ANIMAL-TESTE"
    assert r["tutor_vinculo"].raw == "TUTOR-TESTE"


def test_requisicao_nao_expoe_identidade_se_codigo_for_invalido_ou_repetido():
    layout = carregar_layout_por_tipo("requisicao")
    for texto in (
        "Animal: ANIMAL-TESTE-01",
        "Animal: COD-TESTE-01 - ANIMAL-TESTE-01\n"
        "Animal: COD-TESTE-02 - ANIMAL-TESTE-02",
        "Sexo: F Responsável: TUTOR-TESTE",
    ):
        r = extrair_campos([texto], layout, "ficticio.pdf")
        campo = "sexo" if texto.startswith("Sexo") else "codigo_animal"
        assert r[campo].status == "ambiguo"
        assert r[campo].raw is None


def test_acentos_unicode_decompostos_preservam_valor_original():
    layout = carregar_layout_por_tipo("eco")
    texto = unicodedata.normalize("NFD", "ANÁLISES - MODO M E B\nFração de ejeção  69 %")
    r = extrair_campos([texto], layout, "ficticio.pdf")["fracao_ejecao"]
    assert (r.status, r.raw, r.unidade_raw) == ("ok", "69", "%")


def test_eco_pdf_com_rotulo_quebrado(tmp_path: Path):
    caminho = tmp_path / "eco.pdf"
    pdf = canvas.Canvas(str(caminho))
    for y, texto in [
        (800, "Laudo Ecocardiográfico"),
        (780, "ANÁLISES - MODO M E B"),
        (760, "Parede livre do ventrículo esquerdo"),
        (740, "diástole  0,7 cm"),
        (720, "VALVAS:"),
        (700, "Mitral: MITRAL-TESTE"),
        (680, "Tricúspide: TRICUSPIDE-TESTE"),
        (660, "Aórtica: AORTICA-TESTE"),
        (640, "Pulmonar: PULMONAR-TESTE"),
    ]:
        pdf.drawString(40, y, texto)
    pdf.save()
    resultados = extrair_pdf(caminho)
    assert resultados["parede_livre_ve_diastole"].raw == "0,7"
    assert [resultados[c].raw for c in
            ("valva_mitral", "valva_tricuspide", "valva_aortica", "valva_pulmonar")] == [
                "MITRAL-TESTE", "TRICUSPIDE-TESTE", "AORTICA-TESTE", "PULMONAR-TESTE"]
