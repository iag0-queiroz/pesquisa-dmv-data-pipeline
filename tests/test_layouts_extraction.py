import copy

from src.config import (CONFIG, carregar_layout_por_tipo, carregar_layouts,
                        carregar_yaml, detectar_tipo_documento)
from src.extraction.extractor import AMBIGUO, AUSENTE, OK, extrair_campos


ECO = carregar_layout_por_tipo("eco")


def test_carrega_tres_layouts_e_detecta_assinaturas_yaml():
    assert set(carregar_layouts()) == {"eco", "ecg", "requisicao"}
    assert detectar_tipo_documento(["Laudo Ecocardiográfico"]) == "eco"
    assert detectar_tipo_documento(["ECGDeltaVet", "LAUDO", "SEGMENTOS"]) == "ecg"
    assert detectar_tipo_documento(["Impresso em:", "Animal:", "Responsável:"]) == "requisicao"


def test_layouts_nao_persistem_campos_sensiveis():
    sensiveis = set(carregar_yaml(CONFIG / "campos_sensiveis.yaml")["campos"])

    for layout in carregar_layouts().values():
        assert layout.get("proteger_identidade") is True
        assert all(
            layout["campos"][nome].get("persistir_pesquisa") is False
            for nome in sensiveis & layout["campos"].keys()
        )


def test_tabela_de_medidas_respeita_secao_e_compara_sem_acento_ou_caixa():
    paginas = [
        "ANÁLISES – MODO M E B\n"
        "Septo Interventricular SISTOLE  0,7 cm\n"
        "Ventrículo esquerdo sistole  2,1 cm\n"
        "ANÁLISES - MODO DOPPLER\n"
        "Ventrículo esquerdo sistole  9,9 cm"
    ]
    r = extrair_campos(paginas, ECO, "eco-ficticio.pdf")
    assert r["septo_interventricular_sistole"].raw == "0,7"
    assert (r["ventriculo_esquerdo_sistole"].raw,
            r["ventriculo_esquerdo_sistole"].unidade_raw) == ("2,1", "cm")

    r = extrair_campos([
        "ANALISES - MODO M E B\n"
        "VENTRÍCULO ESQUERDO SISTOLE  2,1 cm"
    ], ECO, "eco-ficticio.pdf")
    assert r["ventriculo_esquerdo_sistole"].status == OK


def test_unidade_sem_valor_e_ausente_e_sufixo_fica_separado():
    layout = copy.deepcopy(ECO)
    layout["campos"]["peso"]["modo"] = "dois_pontos"
    r = extrair_campos([
        "Identificação\nPeso: kg\n"
        "ANÁLISES - MODO M E B\nFração de ejeção  69 % (Simpson)"
    ], layout, "eco-ficticio.pdf")
    assert (r["peso"].status, r["peso"].raw, r["peso"].unidade_raw) == (
        AUSENTE, "", "kg")
    assert (r["fracao_ejecao"].raw, r["fracao_ejecao"].unidade_raw,
            r["fracao_ejecao"].sufixo_raw) == ("69", "%", "Simpson")
    invalido = extrair_campos([
        "ANÁLISES - MODO M E B\nDiâmetro átrio esquerdo  texto"
    ], ECO, "eco-ficticio.pdf")["diametro_atrio_esquerdo"]
    assert invalido.status == AMBIGUO


def test_unidade_com_letras_separadas_e_ausente():
    r = extrair_campos([
        "ANÁLISES - MODO DOPPLER\n"
        "Tempo de relaxamento isovolumétrico  m s"
    ], ECO, "eco-ficticio.pdf")["tempo_relaxamento_isovolumetrico"]

    assert (r.status, r.raw, r.unidade_raw) == (AUSENTE, "", "ms")


def test_valor_composto_e_faixa_sao_explicitos():
    layout = {
        "campos": {
            "peso": {
                "rotulos": ["Peso"], "modo": "dois_pontos", "tipo": "composto",
                "componentes": [
                    {"nome": "kg", "unidades": ["kg"]},
                    {"nome": "gramas", "unidades": ["gramas"]},
                ],
            },
            "frequencia_ritmo": {
                "rotulos": ["Frequência e Ritmo"], "modo": "tabela_espacos",
                "tipo": "composto",
                "padrao_composto": "(?P<frequencia>\\d+)\\s*bpm\\s*-\\s*(?P<ritmo>.+)",
                "unidade_composta": "bpm",
            },
            "fc": {"rotulos": ["F.C."], "modo": "dois_pontos", "tipo": "faixa"},
        }
    }
    r = extrair_campos([
        "Peso: 8 kg e 250 gramas\n"
        "Frequência e Ritmo  90 bpm - ritmo fictício\nF.C.: 80-110 bpm"
    ], layout, "ecg-ficticio.pdf")
    assert r["peso"].status == OK
    assert r["peso"].componentes_raw == {"kg": "8", "gramas": "250"}
    assert r["peso"].unidades_componentes_raw == {"kg": "kg", "gramas": "gramas"}
    assert r["peso"].unidade_raw == "kg + gramas"
    assert r["frequencia_ritmo"].componentes_raw == {
        "frequencia": "90", "ritmo": "ritmo fictício",
    }
    assert r["frequencia_ritmo"].unidade_raw == "bpm"
    assert r["fc"].status == AMBIGUO
    assert r["fc"].motivo == "faixa ambígua até definição da equipe"


def test_extracao_posicional_usa_caixas_de_rotulo_e_valor():
    layout = {"campos": {"pr": {
        "rotulos": ["PR"], "modo": "posicao", "tipo": "numero",
        "unidades": {"ms": 1}, "posicao": {
            "pagina": 1, "rotulo": [0, 0, 25, 12], "valor": [25, 0, 60, 12],
        },
    }}}
    palavras = [[
        {"text": "PR", "x0": 2, "x1": 15, "top": 2, "bottom": 10},
        {"text": "120", "x0": 30, "x1": 45, "top": 2, "bottom": 10},
        {"text": "ms", "x0": 48, "x1": 58, "top": 2, "bottom": 10},
    ]]
    r = extrair_campos(["PR 120 ms"], layout, "ecg-ficticio.pdf", palavras)["pr"]
    assert (r.status, r.raw, r.unidade_raw, r.pagina) == (OK, "120", "ms", 1)
    palavras[0] = [
        {"text": "PR", "x0": 2, "x1": 15, "top": 2, "bottom": 10},
        {"text": "ms", "x0": 30, "x1": 42, "top": 2, "bottom": 10},
    ]
    r = extrair_campos(["PR ms"], layout, "ecg-ficticio.pdf", palavras)["pr"]
    assert (r.status, r.raw, r.unidade_raw) == (AUSENTE, "", "ms")


def test_texto_livre_e_capturado_sem_resumo_ou_interpretacao():
    r = extrair_campos([
        "CÂMARAS ESQUERDAS:\n"
        "Descrição fictícia original.\n"
        "Segunda linha preservada."
    ], ECO, "eco-ficticio.pdf")["camaras_esquerdas"]
    assert r.status == OK
    assert r.raw == "Descrição fictícia original.\nSegunda linha preservada."


def test_requisicao_captura_codigo_sem_nome():
    layout = carregar_layout_por_tipo("requisicao")
    r = extrair_campos(
        ["Animal: COD-TESTE-01 - ANIMAL-TESTE-01\n"
         "Responsável: COD-TUTOR-01 - TUTOR-TESTE-01"],
        layout, "requisicao-ficticio.pdf",
    )
    assert r["codigo_animal"].raw == "COD-TESTE-01"
    assert "ANIMAL-TESTE" not in r["codigo_animal"].raw
    assert r["nome_animal_vinculo"].raw == "ANIMAL-TESTE-01"
    assert r["tutor_vinculo"].raw == "TUTOR-TESTE-01"
    r = extrair_campos(
        ["Responsável: COD-TUTOR-01 - TUTOR-TESTE-01 (CPF: 00000000000)"],
        layout, "requisicao-ficticio.pdf",
    )
    assert r["tutor_vinculo"].status == AMBIGUO
    assert r["tutor_vinculo"].raw is None
    assert all(
        layout["campos"][campo].get("persistir_pesquisa") is False
        for campo in ("codigo_animal", "nome_animal_vinculo", "tutor_vinculo")
    )

    r = extrair_campos(
        ["Animal: ANIMAL-SEM-CODIGO\nResponsavel: TUTOR-TESTE"],
        layout, "requisicao-ficticio.pdf",
    )
    assert r["codigo_animal"].status == AMBIGUO
    assert r["nome_animal_vinculo"].raw == "ANIMAL-SEM-CODIGO"
    assert r["tutor_vinculo"].raw == "TUTOR-TESTE"

    r = extrair_campos(["Peso: 8,000 kg em 01/01/2025"], layout,
                       "requisicao-ficticio.pdf")["peso"]
    assert r.componentes_raw == {"valor": "8,000", "data": "01/01/2025"}
    assert r.unidade_raw == "kg"
