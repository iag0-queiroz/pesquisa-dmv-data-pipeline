import csv
import hashlib
import subprocess
import sys
from pathlib import Path

import pytest
from reportlab.pdfgen import canvas

from scripts import diagnostico_layout


RAIZ = Path(__file__).resolve().parent.parent


def test_diagnostico_nao_revela_conteudo_ou_caminho(tmp_path: Path):
    caminho = tmp_path / "ANIMAL-TESTE-SEGREDO.pdf"
    pdf = canvas.Canvas(str(caminho))
    pdf.drawString(40, 800, "Laudo Ecocardiográfico")
    pdf.drawString(40, 780, "Identificação")
    pdf.drawString(40, 760, "Nome do paciente: ANIMAL-TESTE-SEGREDO")
    pdf.drawString(40, 740, "Responsável: TUTOR-TESTE-SEGREDO")
    pdf.drawString(40, 720, "Peso: 8,5 kg")
    pdf.drawString(40, 700, "CÂMARAS ESQUERDAS:")
    pdf.drawString(40, 680, "TEXTO-FICTICIO-SEGREDO fixture1@example.invalid")
    pdf.save()
    arquivos_antes = set(tmp_path.iterdir())

    proc = subprocess.run(
        [sys.executable, str(RAIZ / "scripts" / "diagnostico_layout.py"), str(caminho)],
        capture_output=True, text=True, encoding="utf-8", check=True,
    )
    saida = proc.stdout + proc.stderr
    assert "tipo: eco" in saida
    assert "páginas com texto: 1" in saida
    assert "peso" in saida and "<n>,<n>" in saida
    assert "rótulo não encontrado" in saida
    for segredo in ("ANIMAL-TESTE-SEGREDO", "TUTOR-TESTE-SEGREDO",
                    "TEXTO-FICTICIO-SEGREDO", "fixture1@example.invalid", "8,5"):
        assert segredo not in saida
    assert set(tmp_path.iterdir()) == arquivos_antes


def test_diagnostico_nao_revela_caminho_em_erro(tmp_path: Path):
    caminho = tmp_path / "ANIMAL-TESTE-SEGREDO.pdf"
    caminho.write_bytes(b"PDF ficticio invalido")
    proc = subprocess.run(
        [sys.executable, str(RAIZ / "scripts" / "diagnostico_layout.py"), str(caminho)],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode != 0
    assert "Erro:" in proc.stderr
    assert "ANIMAL-TESTE-SEGREDO" not in proc.stdout + proc.stderr
    assert "PDF ficticio invalido" not in proc.stdout + proc.stderr


def test_diagnostico_motivos_sao_fixos_e_sem_valores(tmp_path: Path):
    caminho = tmp_path / "eco.pdf"
    pdf = canvas.Canvas(str(caminho))
    for y, texto in [
        (800, "Laudo Ecocardiográfico"),
        (780, "Identificação"),
        (760, "Peso: kg"),
        (740, "Idade:"),
        (720, "ANÁLISES - MODO M E B"),
        (700, "Relação átrio esquerdo/aorta  1,8 / 2,0"),
    ]:
        pdf.drawString(40, y, texto)
    pdf.save()
    proc = subprocess.run(
        [sys.executable, str(RAIZ / "scripts" / "diagnostico_layout.py"), str(caminho)],
        capture_output=True, text=True, encoding="utf-8", check=True,
    )
    linhas = proc.stdout.splitlines()
    assert any("peso | ausente" in linha and "unidade presente sem valor" in linha
               for linha in linhas)
    assert any("idade | ausente" in linha and
               "rótulo encontrado sem valor na mesma linha" in linha for linha in linhas)
    assert any("relacao_ae_ao | ambiguo" in linha and "associação incerta" in linha
               for linha in linhas)
    assert "1,8 / 2,0" not in proc.stdout


def test_diagnostico_pasta_mostra_apenas_contagens_e_preserva_sigilo(tmp_path: Path):
    for nome, peso in (("ANIMAL-SEGREDO-01.pdf", "kg"),
                       ("ANIMAL-SEGREDO-02.pdf", "8,5 kg")):
        pdf = canvas.Canvas(str(tmp_path / nome))
        pdf.drawString(40, 800, "Laudo Ecocardiográfico")
        pdf.drawString(40, 780, "Identificação")
        pdf.drawString(40, 760, f"Peso: {peso}")
        pdf.drawString(40, 740, "Nome do paciente: ANIMAL-TESTE-SEGREDO")
        pdf.save()
    antes = set(tmp_path.iterdir())
    proc = subprocess.run(
        [sys.executable, str(RAIZ / "scripts" / "diagnostico_layout.py"),
         "--pasta", str(tmp_path)],
        capture_output=True, text=True, encoding="utf-8", check=True,
    )
    assert "peso: ok 1, ausente 1, nao_encontrado 0, ambiguo 0" in proc.stdout
    assert "ANIMAL-SEGREDO" not in proc.stdout + proc.stderr
    assert "ANIMAL-TESTE-SEGREDO" not in proc.stdout + proc.stderr
    assert "8,5" not in proc.stdout + proc.stderr
    assert set(tmp_path.iterdir()) == antes


def test_diagnostico_motivo_de_rotulo_em_multiplas_secoes(tmp_path: Path):
    caminho = tmp_path / "ecg.pdf"
    pdf = canvas.Canvas(str(caminho))
    for x, y, texto in [
        (40, 800, "ECGDeltaVet"), (40, 780, "LAUDO"), (40, 760, "SEGMENTOS"),
        (40, 740, "PR"), (150, 740, "100 ms"),
        (40, 720, "PR"), (150, 720, "120 ms"),
        (40, 700, "AMPLITUDE"), (40, 680, "PR: TEXTO-TESTE"),
    ]:
        pdf.drawString(x, y, texto)
    pdf.save()
    proc = subprocess.run(
        [sys.executable, str(RAIZ / "scripts" / "diagnostico_layout.py"), str(caminho)],
        capture_output=True, text=True, encoding="utf-8", check=True,
    )
    assert any("pr | ambiguo" in linha and
               "rótulo encontrado em mais de uma seção" in linha
               for linha in proc.stdout.splitlines())
    assert "TEXTO-TESTE" not in proc.stdout + proc.stderr


def test_diagnostico_pasta_informa_falha_sem_identificar_arquivo(tmp_path: Path):
    (tmp_path / "ANIMAL-SEGREDO.pdf").write_bytes(b"PDF invalido")
    proc = subprocess.run(
        [sys.executable, str(RAIZ / "scripts" / "diagnostico_layout.py"),
         "--pasta", str(tmp_path)],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode != 0
    assert "1 PDF(s)" in proc.stderr
    assert "ANIMAL-SEGREDO" not in proc.stdout + proc.stderr


def _criar_eco_conferencia(caminho: Path, peso: str = "8,5 kg") -> None:
    pdf = canvas.Canvas(str(caminho))
    for y, texto in [
        (800, "Laudo Ecocardiográfico"),
        (780, "Identificação"),
        (760, "Nome do paciente: ANIMAL-TESTE-SEGREDO"),
        (740, "Responsável: TUTOR-TESTE-SEGREDO"),
        (720, f"Peso: {peso}"),
        (710, "Espécie: ANIMAL-TESTE-SEGREDO"),
        (700, "CÂMARAS ESQUERDAS:"),
        (680, "TEXTO-FICTICIO-SEGREDO fixture1@example.invalid"),
    ]:
        pdf.drawString(40, y, texto)
    pdf.save()


def test_saida_recusa_pasta_no_repositorio(tmp_path: Path, capsys: pytest.CaptureFixture[str],
                                           monkeypatch: pytest.MonkeyPatch):
    destino = tmp_path / "subpasta"
    monkeypatch.setattr(diagnostico_layout, "RAIZ", tmp_path)
    monkeypatch.setattr(sys, "argv", ["diagnostico", "arquivo.pdf", "--saida", str(destino)])
    assert diagnostico_layout.main() == 1
    capturado = capsys.readouterr()
    assert "fora do repositório" in capturado.err
    assert not destino.exists()


def test_saida_recusa_raiz_real_do_repositorio(capsys: pytest.CaptureFixture[str],
                                                monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(sys, "argv", ["diagnostico", "arquivo.pdf", "--saida", str(RAIZ)])
    assert diagnostico_layout.main() == 1
    assert "fora do repositório" in capsys.readouterr().err


def test_exportacao_omite_textos_nao_reconhecidos_e_unidades_desconhecidas():
    campo = diagnostico_layout.FieldResult(
        "peso", "8,5 kg TUTOR-TESTE-SEGREDO", "kg TUTOR-TESTE-SEGREDO",
        "ok", "", 1,
    )
    spec = {"tipo": "composto", "componentes": [{"unidades": ["kg"]}]}
    assert diagnostico_layout._valor_controlado(campo, spec, set()) == "[valor omitido]"
    assert diagnostico_layout._unidade_controlada(campo, spec) == ""
    assert diagnostico_layout._valor_controlado(campo, {"tipo": "numero"}, set()) == "[valor omitido]"
    campo.raw = "+1+2"
    assert diagnostico_layout._valor_controlado(campo, {"tipo": "numero"}, set()) == "[valor omitido]"
    campo.raw = "8,5 kg"
    assert diagnostico_layout._valor_controlado(campo, spec, set()) == "8,5 kg"


def test_saida_csv_controlado_sem_imprimir_valores(tmp_path: Path, capsys: pytest.CaptureFixture[str],
                                                   monkeypatch: pytest.MonkeyPatch):
    raiz = tmp_path / "repo"
    raiz.mkdir()
    pdf = raiz / "ANIMAL-TESTE-SEGREDO.pdf"
    _criar_eco_conferencia(pdf)
    destino = tmp_path / "exportacao"
    monkeypatch.setattr(diagnostico_layout, "RAIZ", raiz)
    monkeypatch.setattr(sys, "argv", ["diagnostico", str(pdf), "--saida", str(destino)])
    assert diagnostico_layout.main() == 0
    console = capsys.readouterr()
    csv_path = destino / "conferencia.csv"
    assert csv_path.read_bytes().startswith(b"\xef\xbb\xbf")
    with csv_path.open(encoding="utf-8-sig", newline="") as arquivo:
        leitor = csv.DictReader(arquivo, delimiter=";")
        assert leitor.fieldnames is not None
        assert leitor.fieldnames[:3] == list(diagnostico_layout.COLUNAS_BASE)
        sensiveis = diagnostico_layout._campos_configurados("campos_sensiveis.yaml")
        assert sensiveis.isdisjoint(leitor.fieldnames)
        linhas = list(leitor)
    assert len(linhas) == 1
    linha = linhas[0]
    assert linha["hash_arquivo"] == hashlib.sha256(pdf.read_bytes()).hexdigest()[:12]
    assert linha["tipo_documento"] == "eco"
    assert linha["pagina_referencia"] == "1"
    assert linha["peso"] == "8,5" and linha["peso_unidade"] == "kg"
    assert linha["fracao_ejecao"] == "vazio [nao_encontrado]"
    assert linha["especie"] == "[valor omitido]"
    assert linha["camaras_esquerdas"] == "[texto omitido]"
    texto_csv = str(linhas)
    for segredo in ("ANIMAL-TESTE-SEGREDO", "TUTOR-TESTE-SEGREDO",
                    "TEXTO-FICTICIO-SEGREDO", "fixture1@example.invalid"):
        assert segredo not in texto_csv
        assert segredo not in console.out + console.err
    assert "8,5" not in console.out + console.err
    assert "hash_arquivo" not in console.out + console.err


@pytest.mark.parametrize("criar_pasta", [True, False])
def test_arquivo_unico_saida_existente_ou_inexistente(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch, criar_pasta: bool,
):
    raiz = tmp_path / "repo"
    raiz.mkdir()
    pdf = raiz / "teste.pdf"
    _criar_eco_conferencia(pdf)
    destino = tmp_path / "externo_simulado" / "nova_pasta"
    if criar_pasta:
        destino.mkdir(parents=True)
    monkeypatch.setattr(diagnostico_layout, "RAIZ", raiz)
    monkeypatch.setattr(sys, "argv", ["diagnostico", "--arquivo", str(pdf), "--saida", str(destino)])
    assert diagnostico_layout.main() == 0
    with (destino / "conferencia.csv").open(encoding="utf-8-sig", newline="") as arquivo:
        linhas = list(csv.DictReader(arquivo, delimiter=";"))
    assert len(linhas) == 1
    assert linhas[0]["hash_arquivo"] == hashlib.sha256(pdf.read_bytes()).hexdigest()[:12]
    assert linhas[0]["peso"] == "8,5"
    saida = capsys.readouterr()
    assert "8,5" not in saida.out + saida.err
    assert "ANIMAL-TESTE-SEGREDO" not in saida.out + saida.err


def test_arquivo_unico_erro_de_gravacao_exibe_excecao_real(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch,
):
    raiz = tmp_path / "repo"
    raiz.mkdir()
    pdf = raiz / "teste.pdf"
    _criar_eco_conferencia(pdf)
    destino = tmp_path / "externo_simulado"
    destino.mkdir()
    csv_path = destino / "conferencia.csv"
    csv_path.write_text("conteudo existente", encoding="utf-8")
    with pytest.raises(FileExistsError) as falha:
        csv_path.open("x", encoding="utf-8-sig", newline="")
    monkeypatch.setattr(diagnostico_layout, "RAIZ", raiz)
    monkeypatch.setattr(sys, "argv", ["diagnostico", "--arquivo", str(pdf), "--saida", str(destino)])
    assert diagnostico_layout.main() == 1
    saida = capsys.readouterr()
    assert f"FileExistsError: {falha.value}" in saida.err
    assert "ANIMAL-TESTE-SEGREDO" not in saida.out + saida.err
    assert "TEXTO-FICTICIO-SEGREDO" not in saida.out + saida.err
    assert csv_path.read_text(encoding="utf-8") == "conteudo existente"


def test_arquivo_unico_erro_ao_criar_pasta_exibe_detalhes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch,
):
    raiz = tmp_path / "repo"
    raiz.mkdir()
    pdf = raiz / "teste.pdf"
    _criar_eco_conferencia(pdf)
    bloqueio = tmp_path / "arquivo_existente"
    bloqueio.write_text("bloqueio", encoding="utf-8")
    destino = bloqueio / "pasta"
    with pytest.raises(OSError) as falha:
        destino.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(diagnostico_layout, "RAIZ", raiz)
    monkeypatch.setattr(sys, "argv", ["diagnostico", "--arquivo", str(pdf), "--saida", str(destino)])
    assert diagnostico_layout.main() == 1
    saida = capsys.readouterr()
    assert f"{type(falha.value).__name__}: {falha.value}" in saida.err
    assert "TEXTO-FICTICIO-SEGREDO" not in saida.out + saida.err
    assert bloqueio.read_text(encoding="utf-8") == "bloqueio"


def test_erro_leitura_pdf_permanece_generico(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch,
):
    pdf = tmp_path / "teste.pdf"
    pdf.write_bytes(b"PDF invalido")
    def falhar_leitura(caminho: Path) -> diagnostico_layout.Estrutura:
        raise OSError("TEXTO-FICTICIO-SEGREDO")

    monkeypatch.setattr(diagnostico_layout, "_analisar", falhar_leitura)
    monkeypatch.setattr(sys, "argv", ["diagnostico", "--arquivo", str(pdf)])
    assert diagnostico_layout.main() == 1
    assert "TEXTO-FICTICIO-SEGREDO" not in capsys.readouterr().err


@pytest.mark.parametrize("entradas", [
    ["--arquivo", "um.pdf", "--pasta", "pasta"],
    ["um.pdf", "--arquivo", "outro.pdf"],
])
def test_argumentos_de_entrada_sao_exclusivos(
    entradas: list[str], capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(sys, "argv", ["diagnostico", *entradas])
    with pytest.raises(SystemExit) as saida:
        diagnostico_layout.main()
    assert saida.value.code == 2
    assert "Erro: argumentos inválidos." in capsys.readouterr().err


def test_saida_lote_e_recusa_sobrescrita(tmp_path: Path, capsys: pytest.CaptureFixture[str],
                                         monkeypatch: pytest.MonkeyPatch):
    raiz = tmp_path / "repo"
    raiz.mkdir()
    entrada = raiz / "pdfs"
    entrada.mkdir()
    _criar_eco_conferencia(entrada / "primeiro.pdf")
    _criar_eco_conferencia(entrada / "segundo.pdf", "8.5kg")
    destino = tmp_path / "exportacao"
    monkeypatch.setattr(diagnostico_layout, "RAIZ", raiz)
    monkeypatch.setattr(sys, "argv", ["diagnostico", "--pasta", str(entrada), "--saida", str(destino)])
    assert diagnostico_layout.main() == 0
    with (destino / "conferencia.csv").open(encoding="utf-8-sig", newline="") as arquivo:
        linhas = list(csv.DictReader(arquivo, delimiter=";"))
    assert len(linhas) == 2
    assert [linha["peso"] for linha in linhas] == ["8,5", "8.5"]
    assert [linha["peso_unidade"] for linha in linhas] == ["kg", "kg"]
    assert [linha["hash_arquivo"] for linha in linhas] == [
        hashlib.sha256((entrada / nome).read_bytes()).hexdigest()[:12]
        for nome in ("primeiro.pdf", "segundo.pdf")
    ]
    antes = (destino / "conferencia.csv").read_bytes()
    assert diagnostico_layout.main() == 1
    assert (destino / "conferencia.csv").read_bytes() == antes
    assert "Erro:" in capsys.readouterr().err


def test_saida_lote_nao_grava_csv_parcial(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    raiz = tmp_path / "repo"
    raiz.mkdir()
    entrada = raiz / "pdfs"
    entrada.mkdir()
    _criar_eco_conferencia(entrada / "valido.pdf")
    (entrada / "invalido.pdf").write_bytes(b"PDF ficticio invalido")
    destino = tmp_path / "exportacao"
    monkeypatch.setattr(diagnostico_layout, "RAIZ", raiz)
    monkeypatch.setattr(sys, "argv", ["diagnostico", "--pasta", str(entrada), "--saida", str(destino)])
    assert diagnostico_layout.main() == 1
    assert not destino.exists()


def test_saida_ecg_conserva_faixa_status_e_unidade(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    raiz = tmp_path / "repo"
    raiz.mkdir()
    pdf_path = raiz / "ecg.pdf"
    pdf = canvas.Canvas(str(pdf_path))
    for x, y, texto in [
        (40, 800, "ECGDeltaVet"), (40, 780, "LAUDO"),
        (40, 760, "PARÂMETROS OBSERVADOS"),
        (40, 740, "F.C."), (150, 740, "80-110 bpm"),
        (40, 720, "Ritmo"), (150, 720, "Sinusal"),
        (40, 700, "SEGMENTOS"),
        (40, 680, "PR"), (150, 680, "100 ms"),
    ]:
        pdf.drawString(x, y, texto)
    pdf.save()
    destino = tmp_path / "exportacao"
    monkeypatch.setattr(diagnostico_layout, "RAIZ", raiz)
    monkeypatch.setattr(sys, "argv", ["diagnostico", str(pdf_path), "--saida", str(destino)])
    assert diagnostico_layout.main() == 0
    with (destino / "conferencia.csv").open(encoding="utf-8-sig", newline="") as arquivo:
        linhas = list(csv.DictReader(arquivo, delimiter=";"))
    assert len(linhas) == 1
    assert linhas[0]["fc"] == "80-110"
    assert linhas[0]["fc_unidade"] == "bpm"
    assert linhas[0]["ritmo"] == "Sinusal"
    assert linhas[0]["pr"] == "100"
    assert linhas[0]["pr_unidade"] == "ms"
    colunas = list(linhas[0])
    assert colunas.index("fc") < colunas.index("ritmo") < colunas.index("pr")


def test_status_valor_e_textos_permanecem_protegidos():
    campo = diagnostico_layout.FieldResult("ritmo", "TUTOR-TESTE-SEGREDO", None,
                                          "ambiguo", "", 1)
    estrutura = diagnostico_layout.Estrutura(
        "ecg", ["texto"], {"campos": {"ritmo": {"tipo": "texto"}}}, {"ritmo": campo}
    )
    valor = diagnostico_layout._valor_controlado(campo, estrutura.layout["campos"]["ritmo"], set())
    assert valor == "[valor omitido]"
    campo.raw = "Sinusal"
    assert diagnostico_layout._valor_controlado(campo, {"tipo": "texto"}, set()) == "Sinusal"
    campo.campo = "comentarios"
    assert diagnostico_layout._valor_controlado(campo, {"tipo": "texto"}, {"comentarios"}) == "[texto omitido]"


def test_destino_resolve_caminho_e_link_do_arquivo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    raiz = tmp_path / "repo"
    raiz.mkdir()
    fora = tmp_path / "fora"
    fora.mkdir()
    monkeypatch.setattr(diagnostico_layout, "RAIZ", raiz)
    with pytest.raises(diagnostico_layout.DestinoInternoError):
        diagnostico_layout._destino_saida(fora / ".." / "repo" / "saida")
    interno = raiz / "interno.csv"
    interno.touch()
    try:
        (fora / "conferencia.csv").symlink_to(interno)
    except OSError:
        pytest.skip("criação de link simbólico indisponível")
    with pytest.raises(diagnostico_layout.DestinoInternoError):
        diagnostico_layout._destino_saida(fora)
