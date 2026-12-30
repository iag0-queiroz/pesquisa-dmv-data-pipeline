from pathlib import Path

import pytest
from reportlab.pdfgen import canvas

from src.config import carregar_layout_por_tipo
from src.extraction.extractor import extrair_pdf


@pytest.fixture
def pdf_ecg(tmp_path: Path):
    def criar(linhas: list[tuple[float, float, str]]) -> Path:
        caminho = tmp_path / "ecg_ficticio.pdf"
        pdf = canvas.Canvas(str(caminho))
        pdf.setFont("Helvetica", 10)
        pdf.drawString(40, 800, "ECGDeltaVet")
        pdf.drawString(40, 780, "LAUDO")
        pdf.drawString(40, 740, "SEGMENTOS")
        for x, y, texto in linhas:
            pdf.drawString(x, y, texto)
        pdf.save()
        return caminho

    return criar


def test_mesma_linha_limita_valor_ao_proximo_rotulo(pdf_ecg):
    caminho = pdf_ecg([
        (40, 700, "PR"), (95, 700, "120 ms"),
        (200, 700, "QT"), (250, 700, "180 ms"),
    ])
    r = extrair_pdf(caminho)
    assert (r["pr"].raw, r["pr"].unidade_raw, r["pr"].status) == (
        "120", "ms", "ok")
    assert (r["qt"].raw, r["qt"].unidade_raw, r["qt"].status) == (
        "180", "ms", "ok")


def test_blocos_em_colunas_com_ordem_de_impressao_separada(pdf_ecg):
    caminho = pdf_ecg([
        (40, 700, "PR"), (40, 680, "QT"),
        (150, 680, "180 ms"), (150, 700, "120 ms"),
    ])
    r = extrair_pdf(caminho)
    assert (r["pr"].raw, r["pr"].status) == ("120", "ok")
    assert (r["qt"].raw, r["qt"].status) == ("180", "ok")


def test_unidade_sem_valor_e_ausente(pdf_ecg):
    caminho = pdf_ecg([(40, 700, "PR"), (150, 700, "ms")])
    r = extrair_pdf(caminho)["pr"]
    assert (r.status, r.raw, r.unidade_raw) == ("ausente", "", "ms")


def test_rotulo_semelhante_nao_corresponde(pdf_ecg):
    caminho = pdf_ecg([(40, 700, "PRextra"), (150, 700, "120 ms")])
    assert extrair_pdf(caminho)["pr"].status == "nao_encontrado"


def test_rotulo_com_palavra_adicional_nao_corresponde(pdf_ecg):
    caminho = pdf_ecg([(40, 700, "PR adicional"), (150, 700, "120 ms")])
    assert extrair_pdf(caminho)["pr"].status == "nao_encontrado"


def test_secao_limita_rotulos_iguais(pdf_ecg):
    caminho = pdf_ecg([
        (40, 700, "Onda P"), (150, 700, "40 ms"),
        (40, 660, "AMPLITUDE"),
        (40, 640, "P"), (150, 640, "0,2 mV"),
    ])
    r = extrair_pdf(caminho)
    assert (r["onda_p"].raw, r["onda_p"].unidade_raw) == ("40", "ms")
    assert (r["amplitude_p"].raw, r["amplitude_p"].unidade_raw) == ("0,2", "mV")


def test_rotulo_vazio_nao_recebe_valor_do_proximo(pdf_ecg):
    caminho = pdf_ecg([
        (40, 700, "PR"), (200, 700, "QT"), (250, 700, "180 ms"),
    ])
    r = extrair_pdf(caminho)
    assert r["pr"].status == "ausente"
    assert (r["qt"].status, r["qt"].raw) == ("ok", "180")


def test_rotulos_repetidos_nao_escolhem_uma_associacao(pdf_ecg):
    caminho = pdf_ecg([
        (40, 700, "PR"), (150, 700, "120 ms"),
        (40, 680, "PR"), (150, 680, "130 ms"),
    ])
    r = extrair_pdf(caminho)["pr"]
    assert r.status == "ambiguo"
    assert r.motivo and "associação" in r.motivo


def test_tolerancia_vertical_configuravel(pdf_ecg):
    caminho = pdf_ecg([(40, 700, "PR"), (150, 697, "120 ms")])
    layout = carregar_layout_por_tipo("ecg")
    layout["posicao_relativa"]["tolerancia_vertical"] = 4
    assert extrair_pdf(caminho, layout)["pr"].status == "ok"
    layout["posicao_relativa"]["tolerancia_vertical"] = 1
    r = extrair_pdf(caminho, layout)["pr"]
    assert r.status == "ambiguo"
    assert r.motivo and "associação" in r.motivo


def test_associacoes_concorrentes_sao_ambiguas(pdf_ecg):
    caminho = pdf_ecg([
        (40, 700, "PR"), (150, 703, "120 ms"), (150, 697, "180 ms"),
    ])
    r = extrair_pdf(caminho)["pr"]
    assert r.status == "ambiguo"
    assert r.motivo and "associação" in r.motivo


def test_faixa_de_fc_configurada_preserva_intervalo_e_unidade(pdf_ecg):
    caminho = pdf_ecg([
        (40, 710, "PARÂMETROS OBSERVADOS"),
        (40, 690, "F.C."), (150, 690, "80-110 bpm"),
    ])
    r = extrair_pdf(caminho)["fc"]
    assert (r.status, r.raw, r.unidade_raw) == ("ok", "80-110", "bpm")


def test_fc_configurada_preserva_numero_simples_e_unidade(pdf_ecg):
    caminho = pdf_ecg([
        (40, 710, "PARÂMETROS OBSERVADOS"),
        (40, 690, "F.C."), (150, 690, "95 bpm"),
    ])
    r = extrair_pdf(caminho)["fc"]
    assert (r.status, r.raw, r.unidade_raw) == ("ok", "95", "bpm")


def test_faixa_sem_unidade_configurada_permanece_ambigua(pdf_ecg):
    caminho = pdf_ecg([
        (40, 710, "PARÂMETROS OBSERVADOS"),
        (40, 690, "F.C."), (150, 690, "80-110 bpm"),
    ])
    layout = carregar_layout_por_tipo("ecg")
    layout["campos"]["fc"].pop("aceitar_valor_bruto")
    r = extrair_pdf(caminho, layout)["fc"]
    assert r.status == "ambiguo"
    assert r.raw == "80-110 bpm"
    assert r.motivo and "faixa" in r.motivo


def test_faixa_de_fc_sem_valor_com_unidade_e_ausente(pdf_ecg):
    caminho = pdf_ecg([
        (40, 710, "PARÂMETROS OBSERVADOS"),
        (40, 690, "F.C."), (150, 690, "bpm"),
    ])
    r = extrair_pdf(caminho)["fc"]
    assert (r.status, r.raw, r.unidade_raw) == ("ausente", "", "bpm")


def test_identificacao_usa_secao_laudo(pdf_ecg):
    caminho = pdf_ecg([
        (40, 720, "LAUDO"),
        (40, 700, "Nome do animal:"), (160, 700, "ANIMAL-TESTE"),
        (40, 680, "Proprietário(a):"), (160, 680, "TUTOR-TESTE"),
        (40, 660, "Indicação:"), (160, 660, "MOTIVO-TESTE"),
    ])
    r = extrair_pdf(caminho)
    assert (r["nome_animal"].raw, r["nome_animal"].status) == (
        "ANIMAL-TESTE", "ok")
    assert (r["proprietario"].raw, r["proprietario"].status) == (
        "TUTOR-TESTE", "ok")
    assert (r["indicacao"].raw, r["indicacao"].status) == (
        "MOTIVO-TESTE", "ok")


def test_comentarios_multilinha_abaixo_do_titulo_da_secao(pdf_ecg):
    caminho = pdf_ecg([
        (40, 720, "LAUDO"), (40, 700, "COMENTÁRIOS"),
        (40, 680, "Texto fictício de comentário."),
        (40, 660, "Segunda linha fictícia."),
        (40, 640, "RESPONSÁVEL"),
    ])
    r = extrair_pdf(caminho)["comentarios"]
    assert r.status == "ok"
    assert r.raw == "Texto fictício de comentário.\nSegunda linha fictícia."


def test_sap_sem_numero_fica_ausente_e_saqrs_preserva_valor(pdf_ecg):
    caminho = pdf_ecg([
        (40, 710, "MEDIDAS DE ÂNGULOS"),
        (40, 690, "SÂP"), (110, 690, "graus"),
        (220, 690, "SÂQRS"), (310, 690, "35 graus"),
    ])
    r = extrair_pdf(caminho)
    assert (r["sap"].status, r["sap"].raw, r["sap"].unidade_raw) == (
        "ausente", "", "graus")
    assert (r["saqrs"].status, r["saqrs"].raw, r["saqrs"].unidade_raw) == (
        "ok", "35", "graus")


def test_posicoes_sao_relativas_aos_rotulos(pdf_ecg):
    caminho = pdf_ecg([
        (240, 600, "PR"), (295, 600, "120 ms"),
        (400, 600, "QT"), (450, 600, "180 ms"),
    ])
    r = extrair_pdf(caminho)
    assert (r["pr"].raw, r["qt"].raw) == ("120", "180")


def test_distancia_insuficiente_nao_trunca_um_valor(pdf_ecg):
    caminho = pdf_ecg([(40, 700, "PR"), (150, 700, "120 ms")])
    layout = carregar_layout_por_tipo("ecg")
    layout["posicao_relativa"]["distancia_horizontal_maxima"] = 20
    r = extrair_pdf(caminho, layout)["pr"]
    assert r.status == "ambiguo"
    assert r.raw is None
