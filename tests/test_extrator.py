from pathlib import Path

import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from src.config import carregar_layout
from src.extraction.extractor import (ExtractionError, NoTextLayerError, extrair_campos,
                                      extrair_pdf, ler_paginas)

LAYOUT = carregar_layout()


def _escrever_pdf_sem_texto(caminho: Path) -> None:
    pdf = canvas.Canvas(str(caminho), pagesize=A4)
    pdf.showPage()
    pdf.save()


def _ext(*paginas):
    layout = {
        **LAYOUT,
        "secoes": [],
        "campos": {
            nome: {k: v for k, v in spec.items() if k != "secao"}
            for nome, spec in LAYOUT["campos"].items()
        },
    }
    return extrair_campos(list(paginas), layout, "x.pdf")


def test_todos_os_campos_tem_quatro_atributos():
    r = _ext("Ficha nº: A1\nPeso: 8,5 kg")
    for res in r.values():
        assert hasattr(res, "raw") and hasattr(res, "unidade_raw")
        assert res.status in {"ok", "ausente", "nao_encontrado", "ambiguo"}
        assert res.arquivo == "x.pdf"


def test_valor_unidade_e_origem_com_pagina():
    r = _ext("nada", "Peso: 8,5 kg")["peso"]
    assert (r.raw, r.unidade_raw, r.status, r.pagina) == ("8,5", "kg", "ok", 2)


def test_campo_ausente_vs_nao_encontrado():
    r = _ext("Idade: não informado")
    assert r["idade"].status == "ausente"
    assert r["peso"].status == "nao_encontrado"


def test_campo_ambiguo_dois_numeros():
    r = _ext("Relação átrio esquerdo/aorta  1,8 / 2,0")["relacao_ae_ao"]
    assert r.status == "ambiguo" and r.motivo == "mais de um número"


def test_rotulo_repetido_com_valores_diferentes_e_ambiguo():
    assert _ext("Peso: 8 kg\nPeso: 9 kg")["peso"].status == "ambiguo"


def test_rotulo_repetido_igual_nao_e_ambiguo():
    assert _ext("Peso: 8 kg\nPeso: 8 kg")["peso"].status == "ok"


def test_rotulo_parecido_nao_casa():
    assert _ext("Peso ideal: 9 kg")["peso"].status == "nao_encontrado"
    r = _ext("Ventrículo esquerdo sistole  10 cm")
    assert r["ventriculo_esquerdo_diastole"].status == "nao_encontrado"
    assert r["ventriculo_esquerdo_sistole"].status == "ok"
    assert _ext("FEVE: 60 %")["fracao_ejecao"].status == "nao_encontrado"


def test_acento_e_caixa_nao_importam():
    r = _ext("NOME DO PACIENTE: ANIMAL-TESTE-01")
    assert r["nome_paciente"].raw == "ANIMAL-TESTE-01"
    r = _ext("DIAMETRO ATRIO ESQUERDO  0,7 cm")
    assert r["diametro_atrio_esquerdo"].status == "ok"


def test_texto_antes_do_numero_e_ambiguo():
    assert _ext("Peso: aprox 8 kg")["peso"].status == "ambiguo"


def test_pdf_sem_texto_gera_erro_explicito(tmp_path: Path):
    p = tmp_path / "vazio.pdf"
    _escrever_pdf_sem_texto(p)
    with pytest.raises(NoTextLayerError):
        ler_paginas(p)
    with pytest.raises(NoTextLayerError):
        extrair_pdf(p, LAYOUT)


def test_pdf_corrompido_gera_erro_explicito(tmp_path: Path):
    p = tmp_path / "ruim.pdf"
    p.write_bytes(b"isto nao e um pdf")
    with pytest.raises(ExtractionError):
        ler_paginas(p)
