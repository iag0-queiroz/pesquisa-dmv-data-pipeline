"""Diagnostica a estrutura de PDFs e pode exportar dados controlados."""
from __future__ import annotations

import argparse
import contextlib
import csv
import hashlib
import io
import logging
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pdfplumber

from src.config import CONFIG, carregar_layout_por_tipo, carregar_yaml, detectar_tipo_documento
from src.extraction.extractor import FieldResult, dobrar, extrair_campos

STATUS = ("ok", "ausente", "nao_encontrado", "ambiguo")
RAIZ = Path(__file__).resolve().parent.parent
COLUNAS_BASE = ("hash_arquivo", "tipo_documento", "pagina_referencia")
NUMERO = r"[-+]?[0-9]{1,9}(?:[.,][0-9]{1,9})?"
SEPARADOR = r"(?:\s*(?:-|–|/|a)\s*)"
RITMO = r"(?:sinusal|ritmo sinusal|arritmia sinusal|regular|irregular)"
PADROES_CATEGORIAS = {
    "data": r"[0-9]{2}/[0-9]{2}/[0-9]{4}",
    "data_exame": r"[0-9]{2}/[0-9]{2}/[0-9]{4}",
    "horario": r"[0-9]{1,2}:[0-9]{2}(?::[0-9]{2})?",
    "sexo": r"(?:m|f|macho|femea|masculino|feminino)",
    "especie": r"(?:canino|canina|cao|felino|felina|gato)",
    "raca": r"(?:srd|sem raca definida|poodle|labrador|golden retriever|shih tzu|yorkshire terrier)",
    "pelagem": r"(?:curta|longa|lisa|ondulada|encaracolada)",
    "ritmo": RITMO,
    "idade": rf"{NUMERO}(?:\s*(?:anos?|mes(?:es)?|dias?))(?:\s*(?:e\s*)?{NUMERO}\s*(?:anos?|mes(?:es)?|dias?))*",
    "diametro_ve_normalizado_peso": NUMERO,
    "e_triv": NUMERO,
    "fc": rf"{NUMERO}(?:{SEPARADOR}{NUMERO})?(?:\s*bpm)?",
    "frequencia_ritmo": rf"{NUMERO}\s*bpm\s*-\s*{RITMO}",
    "peso": rf"{NUMERO}\s*(?:kg|g|grama(?:s)?)(?:\s*(?:e\s*)?{NUMERO}\s*(?:kg|g|grama(?:s)?))?(?:\s+em\s+[0-9]{{2}}/[0-9]{{2}}/[0-9]{{4}})?",
}


class DestinoInternoError(ValueError):
    """Destino de exportação dentro do repositório."""


class ErroGravacao(Exception):
    """Falha ao preparar ou gravar a saída."""

    def __init__(self, erro: OSError, limpeza: OSError | None = None) -> None:
        self.erro = erro
        self.limpeza = limpeza
        super().__init__(str(erro))


@dataclass
class Estrutura:
    tipo: str
    paginas: list[str]
    layout: dict
    campos: dict[str, FieldResult]


def _mascara(valor: str | None, status: str) -> str:
    if status in {"ausente", "nao_encontrado"}:
        return "<vazio>"
    if status == "ambiguo":
        return "<ambiguo>"
    if valor is None:
        return "<vazio>"
    if re.fullmatch(r"\d{2}/\d{2}/\d{4}", valor.strip()):
        return "<data>"
    if re.fullmatch(r"[-+]?\d+,\d+", valor.strip()):
        return "<n>,<n>"
    if re.fullmatch(r"[-+]?\d+\.\d+", valor.strip()):
        return "<n>.<n>"
    if re.fullmatch(r"[-+]?\d+", valor.strip()):
        return "<n>"
    return "<texto>"


def _linha_rotulo(texto: str, rotulos: list[str]) -> int | None:
    for numero, linha in enumerate(texto.splitlines(), 1):
        normalizada = dobrar(linha)
        if any(re.search(rf"(?<!\w){re.escape(dobrar(rotulo))}(?!\w)", normalizada)
               for rotulo in rotulos):
            return numero
    return None


def _analisar(caminho: Path) -> Estrutura:
    limite_anterior = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with pdfplumber.open(caminho) as pdf:
                paginas = [pagina.extract_text() or "" for pagina in pdf.pages]
                palavras = [pagina.extract_words(y_tolerance=1) for pagina in pdf.pages]
            if not any(pagina.strip() for pagina in paginas):
                raise ValueError("PDF sem texto")
            tipo = detectar_tipo_documento(paginas)
            if tipo not in {"eco", "ecg", "requisicao"}:
                raise ValueError("tipo não suportado")
            layout = carregar_layout_por_tipo(tipo)
            campos = extrair_campos(paginas, layout, "", palavras)
    finally:
        logging.disable(limite_anterior)
    for nome, campo in campos.items():
        if not re.fullmatch(r"[a-z_][a-z0-9_]*", nome):
            raise ValueError("nome de campo inválido")
        if campo.status not in STATUS:
            raise ValueError("status de campo inválido")
    return Estrutura(tipo, paginas, layout, campos)


def _secoes_com_rotulo(estrutura: Estrutura, nome: str) -> set[str]:
    titulos = {
        dobrar(titulo).strip().rstrip(":").replace("–", "-").replace("—", "-"):
        secao.get("chave", secao["titulo"])
        for secao in estrutura.layout.get("secoes", [])
        for titulo in [secao["titulo"], *secao.get("variantes", [])]
    }
    rotulos = estrutura.layout["campos"][nome]["rotulos"]
    padroes = [re.compile(rf"(?<!\w){re.escape(dobrar(r))}(?=\s|:|$)")
               for r in rotulos]
    secao = None
    encontradas: set[str] = set()
    for texto in estrutura.paginas:
        for linha in texto.splitlines():
            normalizada = dobrar(linha).strip()
            titulo = normalizada.rstrip(":").replace("–", "-").replace("—", "-")
            if titulo in titulos:
                secao = titulos[titulo]
            elif secao is not None and any(p.search(normalizada) for p in padroes):
                encontradas.add(secao)
    return encontradas


def _motivo(campo: FieldResult, estrutura: Estrutura) -> str:
    if campo.status == "nao_encontrado":
        return "rótulo não encontrado"
    if campo.status == "ausente":
        if campo.unidade_raw:
            return "unidade presente sem valor"
        return "rótulo encontrado sem valor na mesma linha"
    if len(_secoes_com_rotulo(estrutura, campo.campo)) > 1:
        return "rótulo encontrado em mais de uma seção"
    return "associação incerta"


def _destino_saida(pasta: Path) -> Path:
    raiz = RAIZ.resolve()
    pasta = pasta.resolve()
    destino = (pasta / "conferencia.csv").resolve()
    if pasta.is_relative_to(raiz) or destino.is_relative_to(raiz):
        raise DestinoInternoError
    return pasta / "conferencia.csv"


def _campos_configurados(nome: str) -> set[str]:
    campos = carregar_yaml(CONFIG / nome).get("campos")
    if not isinstance(campos, list) or not all(isinstance(c, str) for c in campos):
        raise ValueError("configuração de campos inválida")
    return set(campos)


def _valor_controlado(campo: FieldResult, spec: dict, textuais: set[str]) -> str:
    if not campo.raw:
        return "vazio"
    if campo.campo in textuais:
        return "[texto omitido]"
    padrao = PADROES_CATEGORIAS.get(campo.campo)
    if spec.get("tipo") == "numero":
        padrao = rf"{NUMERO}(?:{SEPARADOR}{NUMERO})*"
    if padrao and re.fullmatch(padrao, dobrar(campo.raw), re.IGNORECASE):
        return campo.raw
    return "[valor omitido]"


def _unidade_controlada(campo: FieldResult, spec: dict) -> str:
    if not campo.unidade_raw:
        return ""
    unidades = list((spec.get("unidades") or {}).keys())
    unidades.extend(u for parte in spec.get("componentes", []) for u in parte.get("unidades", []))
    return campo.unidade_raw if any(
        dobrar(u) == dobrar(campo.unidade_raw) for u in unidades
    ) else ""


def _campos_na_ordem(estrutura: Estrutura) -> list[str]:
    titulos = {
        dobrar(titulo).strip().rstrip(":").replace("–", "-").replace("—", "-"):
        secao.get("chave", secao["titulo"])
        for secao in estrutura.layout.get("secoes", [])
        for titulo in [secao["titulo"], *secao.get("variantes", [])]
    }
    secoes = {
        nome: secao.get("chave", secao["titulo"])
        for secao in estrutura.layout.get("secoes", [])
        for nome in secao.get("campos", [])
    }
    posicoes: dict[str, tuple[int, int, int]] = {}
    ativa = None
    for pagina, texto in enumerate(estrutura.paginas, 1):
        linhas = texto.splitlines()
        for indice, linha in enumerate(linhas):
            titulo = dobrar(linha).strip().rstrip(":").replace("–", "-").replace("—", "-")
            if titulo in titulos:
                ativa = titulos[titulo]
            trecho = dobrar(linha)
            if indice + 1 < len(linhas):
                trecho += " " + dobrar(linhas[indice + 1].strip())
            for nome, campo in estrutura.campos.items():
                if nome in posicoes or campo.pagina != pagina:
                    continue
                spec = estrutura.layout["campos"][nome]
                secao = spec.get("secao") or secoes.get(nome)
                if secao and secao != ativa:
                    continue
                for rotulo in sorted(spec["rotulos"], key=len, reverse=True):
                    padrao = rf"(?<!\w){re.escape(dobrar(rotulo))}(?!\w)"
                    match = re.search(padrao, trecho)
                    if match and match.start() < len(dobrar(linha)):
                        posicoes[nome] = (pagina, indice, match.start())
                        break
    ordem_layout = {nome: indice for indice, nome in enumerate(estrutura.campos)}
    return sorted(estrutura.campos, key=lambda nome: (
        posicoes.get(nome, (len(estrutura.paginas) + 1, 0, 0)), ordem_layout[nome]
    ))


def _linha_csv(caminho: Path, estrutura: Estrutura, sensiveis: set[str],
               textuais: set[str]) -> dict[str, str | int]:
    h = hashlib.sha256()
    with caminho.open("rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1 << 20), b""):
            h.update(bloco)
    linha: dict[str, str | int] = {
        "hash_arquivo": h.hexdigest()[:12],
        "tipo_documento": estrutura.tipo,
        "pagina_referencia": next((i for i, p in enumerate(estrutura.paginas, 1) if p.strip()), ""),
    }
    for nome in _campos_na_ordem(estrutura):
        campo = estrutura.campos[nome]
        spec = estrutura.layout["campos"][nome]
        if nome in sensiveis or spec.get("persistir_pesquisa") is False:
            continue
        valor = _valor_controlado(campo, spec, textuais)
        linha[nome] = f"{valor} [{campo.status}]" if campo.status != "ok" else valor
        if spec.get("tipo") in {"numero", "faixa"} and spec.get("unidades"):
            linha[f"{nome}_unidade"] = _unidade_controlada(campo, spec)
    return linha


def _escrever_csv(destino: Path, linhas: list[dict[str, str | int]]) -> None:
    buffer = io.StringIO(newline="")
    colunas = list(dict.fromkeys(coluna for linha in linhas for coluna in linha))
    escritor = csv.DictWriter(buffer, fieldnames=colunas, delimiter=";")
    escritor.writeheader()
    escritor.writerows(linhas)
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino = _destino_saida(destino.parent)
        arquivo = destino.open("x", encoding="utf-8-sig", newline="")
    except OSError as erro:
        raise ErroGravacao(erro) from erro
    try:
        with arquivo:
            arquivo.write(buffer.getvalue())
    except OSError as erro:
        try:
            destino.unlink(missing_ok=True)
        except OSError as limpeza:
            raise ErroGravacao(erro, limpeza) from erro
        raise ErroGravacao(erro) from erro
    except UnicodeError:
        destino.unlink(missing_ok=True)
        raise


def diagnosticar(caminho: Path, destino: Path | None = None) -> None:
    estrutura = _analisar(caminho)
    if destino is not None:
        sensiveis = _campos_configurados("campos_sensiveis.yaml")
        textuais = _campos_configurados("campos_textuais.yaml")
        _escrever_csv(destino, [_linha_csv(caminho, estrutura, sensiveis, textuais)])
    print(f"tipo: {estrutura.tipo}")
    print(f"páginas com texto: {sum(bool(p.strip()) for p in estrutura.paginas)}")
    print("campos: nome | status | página | linha aproximada | máscara | motivo")
    for nome, campo in estrutura.campos.items():
        linha = None
        if campo.pagina is not None and 1 <= campo.pagina <= len(estrutura.paginas):
            linha = _linha_rotulo(estrutura.paginas[campo.pagina - 1],
                                  estrutura.layout["campos"][nome]["rotulos"])
        motivo = _motivo(campo, estrutura) if campo.status != "ok" else "-"
        print(f"{nome} | {campo.status} | {campo.pagina or '-'} | "
              f"{linha or '-'} | {_mascara(campo.raw, campo.status)} | {motivo}")


def diagnosticar_pasta(pasta: Path, destino: Path | None = None) -> bool:
    if not pasta.is_dir():
        raise ValueError("pasta inválida")
    caminhos = sorted(p for p in pasta.iterdir() if p.is_file() and p.suffix.lower() == ".pdf")
    if not caminhos:
        raise ValueError("pasta sem PDFs")
    contagens: dict[str, Counter[str]] = {}
    linhas: list[dict[str, str | int]] = []
    sensiveis = _campos_configurados("campos_sensiveis.yaml") if destino is not None else set()
    textuais = _campos_configurados("campos_textuais.yaml") if destino is not None else set()
    falhas = 0
    for caminho in caminhos:
        try:
            estrutura = _analisar(caminho)
        except Exception:
            # Nenhuma exceção de PDF deve revelar caminhos ou conteúdo.
            falhas += 1
            continue
        for nome, campo in estrutura.campos.items():
            contagens.setdefault(nome, Counter())[campo.status] += 1
        if destino is not None:
            linhas.append(_linha_csv(caminho, estrutura, sensiveis, textuais))
    for nome, contagem in sorted(contagens.items()):
        print(f"{nome}: " + ", ".join(f"{status} {contagem[status]}" for status in STATUS))
    if falhas:
        print(f"Erro: {falhas} PDF(s) não puderam ser diagnosticados.", file=sys.stderr)
        return False
    if destino is not None:
        _escrever_csv(destino, linhas)
    return True


class _ParserSeguro(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.exit(2, "Erro: argumentos inválidos.\n")


def main() -> int:
    parser = _ParserSeguro(description=__doc__)
    parser.add_argument("pdf", type=Path, nargs="?")
    parser.add_argument("--arquivo", type=Path)
    parser.add_argument("--pasta", type=Path)
    parser.add_argument("--saida", type=Path)
    args = parser.parse_args()
    if sum(entrada is not None for entrada in (args.pdf, args.arquivo, args.pasta)) != 1:
        parser.error("informe exatamente um PDF ou uma pasta")
    try:
        try:
            destino = _destino_saida(args.saida) if args.saida is not None else None
        except OSError as erro:
            raise ErroGravacao(erro) from erro
        if args.pasta is not None:
            return 0 if diagnosticar_pasta(args.pasta, destino) else 1
        diagnosticar(args.arquivo if args.arquivo is not None else args.pdf, destino)
    except DestinoInternoError:
        print("Erro: a pasta de saída deve ficar fora do repositório.", file=sys.stderr)
        return 1
    except ErroGravacao as erro:
        print(f"Erro: ao gravar: {type(erro.erro).__name__}: {erro.erro}", file=sys.stderr)
        if erro.limpeza is not None:
            print(f"Erro ao remover arquivo parcial: {type(erro.limpeza).__name__}: "
                  f"{erro.limpeza}", file=sys.stderr)
        return 1
    except Exception:
        # Mensagens de bibliotecas podem incluir caminhos ou texto do documento.
        print("Erro: não foi possível diagnosticar ou gravar a conferência.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
