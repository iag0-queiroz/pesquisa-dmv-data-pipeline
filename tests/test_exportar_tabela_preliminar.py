from pathlib import Path

from openpyxl import load_workbook

from scripts import exportar_tabela_preliminar as exportador
from src.database.animal_key import conectar
from src.extraction.extractor import FieldResult, OK


def _campo(nome: str, raw: str | None, status: str = OK,
           unidade: str | None = None) -> FieldResult:
    return FieldResult(nome, raw, unidade, status, "ficticio.pdf", 1)


def _requisicao(codigo: str, nome: str, tutor: str) -> exportador.Documento:
    campos = {
        "codigo_animal": _campo("codigo_animal", codigo),
        "nome_animal_vinculo": _campo("nome_animal_vinculo", nome),
        "tutor_vinculo": _campo("tutor_vinculo", tutor),
        "especie": _campo("especie", "canina"),
        "raca": _campo("raca", "raça fictícia"),
    }
    doc = exportador.Documento("REQ-TESTE", "REQUISICAO", campos)
    doc.par = exportador._par_identidade(campos, "requisicao")
    doc.identificacao_provisoria = exportador._rotulo_provisorio(
        campos, "requisicao")
    return doc


def _ecg(ref: str, nome: str, tutor: str) -> exportador.Documento:
    campos = {
        "nome_animal": _campo("nome_animal", nome),
        "proprietario": _campo("proprietario", tutor),
        "fc": _campo("fc", "95", unidade="bpm"),
        "comentarios": _campo("comentarios", "TEXTO-FICTICIO-PRIVADO"),
    }
    doc = exportador.Documento(ref, "ECG", campos)
    doc.par = exportador._par_identidade(campos, "ecg")
    doc.identificacao_provisoria = exportador._rotulo_provisorio(campos, "ecg")
    return doc


def test_vinculo_exato_substitui_par_provisorio_por_id(tmp_path: Path):
    requisicao = _requisicao("COD-TESTE-01", "Animal Teste", "Tutor Teste")
    ecg = _ecg("ECG-TESTE-01", " animal   teste ", "TUTOR TESTE")
    sem_vinculo = _ecg("ECG-TESTE-02", "Outro Animal", "Outro Tutor")
    chave = conectar(tmp_path / "chave.db")
    try:
        exportador._vincular_requisicoes([requisicao], [ecg, sem_vinculo], chave)
    finally:
        chave.close()

    assert requisicao.animal_id == ecg.animal_id
    assert ecg.status_vinculo == "nome_tutor_corrobora_codigo"
    assert ecg.identificacao_provisoria is not None
    assert sem_vinculo.animal_id is None
    assert sem_vinculo.status_vinculo == "provisorio_nome_tutor"


def test_par_que_corresponde_a_codigos_distintos_fica_em_conflito(tmp_path: Path):
    primeiro = _requisicao("COD-TESTE-01", "Animal Teste", "Tutor Teste")
    segundo = _requisicao("COD-TESTE-02", "Animal Teste", "Tutor Teste")
    ecg = _ecg("ECG-TESTE-01", "Animal Teste", "Tutor Teste")
    chave = conectar(tmp_path / "chave.db")
    try:
        exportador._vincular_requisicoes([primeiro, segundo], [ecg], chave)
    finally:
        chave.close()

    assert ecg.animal_id is None
    assert ecg.status_vinculo == "conflito_de_vinculo"
    assert ecg.identificacao_provisoria == "Animal Teste - Tutor Teste"


def test_planilha_oculta_nomes_ligados_e_omite_texto_livre(tmp_path: Path):
    requisicao = _requisicao("COD-TESTE-01", "Animal Teste", "Tutor Teste")
    ligado = _ecg("ECG-TESTE-01", "Animal Teste", "Tutor Teste")
    provisoria = _ecg("ECG-TESTE-02", "Outro Animal", "Outro Tutor")
    chave = conectar(tmp_path / "chave.db")
    try:
        exportador._vincular_requisicoes(
            [requisicao], [ligado, provisoria], chave)
    finally:
        chave.close()

    destino = tmp_path / "tabela.xlsx"
    exportador._gerar_livro([ligado, provisoria], [requisicao], destino, False)
    livro = load_workbook(destino, data_only=True)
    documentos = list(livro["Documentos"].iter_rows(min_row=2, values_only=True))
    linha_ligada = next(linha for linha in documentos if linha[0] == ligado.ref)
    linha_provisoria = next(linha for linha in documentos if linha[0] == provisoria.ref)
    assert linha_ligada[1] == ligado.animal_id
    assert linha_ligada[2] is None
    assert linha_provisoria[1] is None
    assert linha_provisoria[2] == "Outro Animal - Outro Tutor"

    campos = list(livro["Campos"].iter_rows(min_row=2, values_only=True))
    conteudo = repr(campos)
    assert "Animal Teste" not in conteudo
    assert "Tutor Teste" not in conteudo
    assert "TEXTO-FICTICIO-PRIVADO" not in conteudo
    assert "[texto livre omitido]" in conteudo
    livro.close()


def test_exportacao_recusa_saida_dentro_do_repositorio(tmp_path: Path,
                                                       monkeypatch):
    raiz = tmp_path / "repo"
    raiz.mkdir()
    monkeypatch.setattr(exportador, "RAIZ", raiz)
    try:
        exportador.exportar_tabela(
            raiz / "eco", raiz / "ecg", raiz / "requisicoes",
            raiz / "saida" / "tabela.xlsx",
        )
    except ValueError as erro:
        assert "fora do repositório" in str(erro)
    else:
        raise AssertionError("a exportação deveria recusar a saída interna")
