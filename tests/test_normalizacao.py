from src.config import carregar_layout
from src.extraction.extractor import extrair_campos
from src.normalization.normalize import (normalizar_campo, normalizar_documento,
                                         parse_numero, pendencias_obrigatorias)

LAYOUT = carregar_layout()


def _norm(linhas, campo, limites=None):
    texto = "\n".join(linhas)
    if campo in {"peso", "idade", "raca", "sexo", "nome_paciente"}:
        texto = "Identificação\n" + texto
    elif campo in {"diametro_atrio_esquerdo", "relacao_ae_ao"}:
        texto = "ANÁLISES - MODO M E B\n" + texto
    brutos = extrair_campos([texto], LAYOUT, "x.pdf")
    return normalizar_campo(brutos[campo], LAYOUT["campos"][campo], limites)


def test_virgula_decimal():
    assert parse_numero("1,82") == (1.82, None)
    assert _norm(["Relação átrio esquerdo/aorta  1,82"],
                 "relacao_ae_ao").valor == 1.82


def test_peso_com_espaco_e_colado_equivalem():
    a = _norm(["Peso: 8,5 kg"], "peso")
    b = _norm(["Peso: 8.5kg"], "peso")
    assert (a.valor, a.unidade, a.status) == (8.5, "kg", "ok")
    assert (b.valor, b.unidade, b.status) == (8.5, "kg", "ok")


def test_unidade_diferente_converte_para_canonica():
    spec = {
        "tipo": "numero", "unidade_canonica": "mm",
        "unidades": {"mm": 1, "cm": 10}, "unidade_obrigatoria": True,
    }
    from src.extraction.extractor import FieldResult

    bruto = FieldResult("medida", "2,8", "cm", "ok", "x.pdf", 1)
    n = normalizar_campo(bruto, spec)
    assert (n.valor, n.unidade, n.status) == (28.0, "mm", "ok")
    assert _norm(["Peso: 8500 g"], "peso").valor == 8.5


def test_unidade_desconhecida_e_ambigua():
    n = _norm(["Peso: 8,5 lb"], "peso")
    assert n.status == "ambiguo" and n.motivo == "unidade desconhecida"


def test_unidade_obrigatoria_ausente_nao_e_presumida():
    n = _norm(["Peso: 8,5"], "peso")
    assert n.status == "ambiguo" and n.motivo == "unidade ausente"


def test_unidade_em_campo_sem_unidade_e_ambigua():
    assert _norm(["Relação átrio esquerdo/aorta  1,8 mm"],
                 "relacao_ae_ao").status == "ambiguo"


def test_separadores_ambiguos():
    for t in ("1.234,5", "1.234.567", "1,2,3"):
        assert parse_numero(t)[0] is None


def test_limite_vem_de_config_e_vazio_nao_valida():
    assert _norm(["Peso: 500 kg"], "peso", {}).status == "ok"
    n = _norm(["Peso: 500 kg"], "peso", {"peso": {"min": 0, "max": 100}})
    assert n.status == "ambiguo" and n.motivo == "fora do limite técnico"


def test_ausente_e_nao_encontrado_passam_sem_valor():
    brutos = extrair_campos(["Identificação\nIdade: não informado"], LAYOUT, "x.pdf")
    normas = normalizar_documento(brutos, LAYOUT)
    assert normas["idade"].status == "ausente" and normas["idade"].valor is None
    assert normas["peso"].status == "nao_encontrado" and normas["peso"].valor is None


def test_eco_nao_define_numero_de_ficha():
    assert "identificador" not in LAYOUT
    assert "ficha" not in LAYOUT["campos"]
    brutos = extrair_campos(["Identificação\nPeso: 8 kg"], LAYOUT, "x.pdf")
    assert pendencias_obrigatorias(normalizar_documento(brutos, LAYOUT), LAYOUT) == []
