"""Extração de campos de laudos em PDF com camada de texto.

Cada campo devolve valor bruto, unidade bruta, status e origem (arquivo, página).
Nunca infere valor: rótulo ausente é `nao_encontrado`, valor vazio é `ausente`.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

import pdfplumber

from src.config import carregar_layout_por_tipo, detectar_tipo_documento
from src.extraction.relative_position import Associacao, associar

OK = "ok"
AUSENTE = "ausente"
NAO_ENCONTRADO = "nao_encontrado"
AMBIGUO = "ambiguo"

TOKENS_AUSENTE = {
    "", "-", "--", "n/d", "nd", "nao informado", "nao informada",
    "nao avaliado", "nao avaliada", "ausente",
}
NUM_RE = re.compile(r"[-+]?\d[\d.,]*")


class ExtractionError(Exception):
    """PDF ilegível ou corrompido."""


class NoTextLayerError(ExtractionError):
    """PDF sem camada de texto (provável escaneado)."""


@dataclass
class FieldResult:
    campo: str
    raw: str | None
    unidade_raw: str | None
    status: str
    arquivo: str
    pagina: int | None
    motivo: str | None = None
    sufixo_raw: str | None = None
    componentes_raw: dict[str, str] | None = None
    unidades_componentes_raw: dict[str, str] | None = None


Word = dict[str, Any]


def dobrar(texto: str) -> str:
    """Minúsculas e sem acento, preservando o comprimento (para fatiar o original)."""
    return "".join(
        c for c in unicodedata.normalize("NFD", texto).lower()
        if not unicodedata.combining(c)
    )


def ler_paginas(caminho: Path) -> list[str]:
    """Texto por página. Erro explícito se ilegível ou sem texto."""
    try:
        with pdfplumber.open(caminho) as pdf:
            paginas = [(p.extract_text() or "") for p in pdf.pages]
    except Exception as exc:  # pdfminer lança vários tipos
        raise ExtractionError(f"PDF ilegível ({type(exc).__name__})") from exc
    if not any(p.strip() for p in paginas):
        raise NoTextLayerError("PDF sem camada de texto")
    return paginas


def _padrao(rotulos: list[str], separador: str) -> re.Pattern[str]:
    alternativas = "|".join(
        re.escape(dobrar(r)) for r in sorted(rotulos, key=len, reverse=True)
    )
    return re.compile(rf"^\s*(?:{alternativas}){separador}(.*)$")


def _padrao_tabela(rotulos: list[str]) -> re.Pattern[str]:
    alternativas = "|".join(
        re.escape(dobrar(r)) for r in sorted(rotulos, key=len, reverse=True)
    )
    return re.compile(rf"^\s*(?:{alternativas})(?:\s+|$)(.*?)\s*$")


def _normalizar_titulo(texto: str) -> str:
    return re.sub(r"\s+", " ", dobrar(texto).strip().rstrip(":")).replace("–", "-").replace("—", "-")


def _mapa_secoes(layout: dict[str, Any]) -> dict[str, str]:
    return {
        campo: secao.get("chave", secao["titulo"])
        for secao in layout.get("secoes", [])
        for campo in secao.get("campos", [])
    }


def _linhas_no_escopo(paginas: list[str], layout: dict[str, Any],
                      campo: str, spec: dict[str, Any]) -> list[tuple[int, str]]:
    secao_campo = spec.get("secao") or _mapa_secoes(layout).get(campo)
    if secao_campo is None:
        return [(num, linha) for num, texto in enumerate(paginas, 1)
                for linha in texto.splitlines()]

    titulos: dict[str, str] = {}
    for secao in layout.get("secoes", []):
        chave = secao.get("chave", secao["titulo"])
        for titulo in [secao["titulo"], *secao.get("variantes", [])]:
            titulos[_normalizar_titulo(titulo)] = chave

    linhas: list[tuple[int, str]] = []
    ativa: str | None = None
    for pagina, texto in enumerate(paginas, 1):
        for linha in texto.splitlines():
            chave = titulos.get(_normalizar_titulo(linha))
            if chave is not None:
                if spec.get("multilinha") and ativa == secao_campo:
                    linhas.append((pagina, "\x00"))
                ativa = chave
                if spec.get("multilinha") and ativa == secao_campo:
                    linhas.append((pagina, linha))
                continue
            if ativa == secao_campo:
                linhas.append((pagina, linha))
    return linhas


def _unir_rotulos_quebrados(linhas: list[tuple[int, str]],
                            rotulos: list[str]) -> list[tuple[int, str]]:
    """Une somente linhas consecutivas que formam um rótulo completo."""
    alvos = [dobrar(rotulo) for rotulo in rotulos]
    resultado: list[tuple[int, str]] = []
    i = 0
    while i < len(linhas):
        pagina, linha = linhas[i]
        prefixo = dobrar(linha.strip())
        if i + 1 < len(linhas) and linhas[i + 1][0] == pagina:
            unida = linha.strip() + " " + linhas[i + 1][1].strip()
            normalizada = dobrar(unida)
            if any(alvo.startswith(prefixo + " ") and
                   (normalizada == alvo or normalizada.startswith(alvo + " "))
                   for alvo in alvos):
                resultado.append((pagina, unida))
                i += 2
                continue
        resultado.append((pagina, linha))
        i += 1
    return resultado


def _achar(linhas: Sequence[tuple[int, str]],
           padrao: re.Pattern[str]) -> list[tuple[int, str]]:
    achados: list[tuple[int, str]] = []
    for num, linha in linhas:
        normalizada = dobrar(linha)
        m = padrao.match(normalizada)
        if m:
            inicio = m.start(1)
            posicoes = [i for i, letra in enumerate(linha) for _ in dobrar(letra)]
            indice_original = posicoes[inicio] if inicio < len(posicoes) else len(linha)
            achados.append((num, linha[indice_original:].strip()))
    return achados


def _resultado(campo: str, arquivo: str, status: str, pagina: int | None = None,
               raw: str | None = None, unidade: str | None = None,
               motivo: str | None = None, sufixo: str | None = None,
               componentes: dict[str, str] | None = None,
               unidades_componentes: dict[str, str] | None = None) -> FieldResult:
    return FieldResult(campo, raw, unidade, status, arquivo, pagina, motivo,
                       sufixo, componentes, unidades_componentes)


def _match_posicao(caixa: Sequence[float], palavras: Sequence[Word]) -> str:
    x0, top, x1, bottom = caixa
    selecionadas = [
        str(p["text"]) for p in palavras
        if x0 <= float(p["x0"]) and float(p["x1"]) <= x1
        and top <= float(p["top"]) and float(p["bottom"]) <= bottom
    ]
    return " ".join(selecionadas).strip()


def _extrair_posicao(campo: str, spec: dict[str, Any], arquivo: str,
                     palavras: Sequence[Sequence[Word]] | None) -> FieldResult:
    posicao = spec.get("posicao") or {}
    if palavras is None or not posicao.get("rotulo") or not posicao.get("valor"):
        return _resultado(campo, arquivo, AMBIGUO,
                          motivo="coordenadas de rótulo e valor não configuradas")
    pagina_indice = int(posicao.get("pagina", 1)) - 1
    if pagina_indice < 0 or pagina_indice >= len(palavras):
        return _resultado(campo, arquivo, AMBIGUO,
                          motivo="página das coordenadas fora do documento")
    rotulo = _match_posicao(posicao["rotulo"], palavras[pagina_indice])
    valor = _match_posicao(posicao["valor"], palavras[pagina_indice])
    rotulos = {dobrar(r).strip() for r in spec.get("rotulos", [])}
    if dobrar(rotulo).strip() not in rotulos:
        return _resultado(campo, arquivo, NAO_ENCONTRADO,
                          motivo="rótulo ausente nas coordenadas configuradas")
    if not valor or dobrar(valor).strip() in TOKENS_AUSENTE:
        return _resultado(campo, arquivo, AUSENTE, pagina_indice + 1,
                          valor or "", motivo="valor vazio na posição configurada")
    return _interpretar_valor(campo, spec, arquivo, pagina_indice + 1, valor)


def _interpretar_valor(campo: str, spec: dict[str, Any], arquivo: str,
                       pagina: int, valor: str) -> FieldResult:
    tipo = spec.get("tipo", "texto")
    if dobrar(valor).strip() in TOKENS_AUSENTE:
        return _resultado(campo, arquivo, AUSENTE, pagina, valor,
                          motivo="valor vazio no laudo")
    if tipo == "faixa":
        unidade = next(
            (u for u in spec.get("unidades", {})
             if dobrar(u) == dobrar(valor).strip()), None,
        )
        if unidade:
            return _resultado(campo, arquivo, AUSENTE, pagina, "",
                              unidade, "unidade sem valor")
        if spec.get("aceitar_valor_bruto"):
            match = re.fullmatch(
                r"\s*(?P<valor>[-+]?\d[\d.,]*(?:\s*(?:-|–|—|/|a)\s*"
                r"[-+]?\d[\d.,]*)?)\s*(?P<unidade>.*?)\s*",
                valor, re.IGNORECASE,
            )
            if match:
                unidade = match.group("unidade").strip()
                unidade_configurada = next(
                    (u for u in spec.get("unidades", {})
                     if dobrar(u) == dobrar(unidade)),
                    None,
                )
                if unidade_configurada:
                    return _resultado(
                        campo, arquivo, OK, pagina, match.group("valor").strip(),
                        unidade,
                    )
        return _resultado(campo, arquivo, AMBIGUO, pagina, valor,
                          motivo="faixa ambígua até definição da equipe")

    if tipo == "composto":
        padrao_composto = spec.get("padrao_composto")
        if padrao_composto:
            match = re.search(padrao_composto, valor, re.IGNORECASE)
            if match:
                grupos = match.groupdict()
                componentes = {
                    nome: parte.strip() for nome, parte in grupos.items()
                    if parte is not None and nome != "unidade"
                    and not nome.startswith("unidade_")
                }
                unidades_componentes = {
                    nome.removeprefix("unidade_"): parte.strip()
                    for nome, parte in grupos.items()
                    if parte is not None and nome.startswith("unidade_")
                }
                return _resultado(campo, arquivo, OK, pagina, valor,
                                  unidade=grupos.get("unidade")
                                  or spec.get("unidade_composta"),
                                  componentes=componentes,
                                  unidades_componentes=unidades_componentes or None)
        componentes: dict[str, str] = {}
        unidades_componentes: dict[str, str] = {}
        restante = valor
        for parte in spec.get("componentes", []):
            unidade_regex = "|".join(re.escape(u) for u in parte.get("unidades", []))
            padrao = re.search(
                rf"([-+]?\d[\d.,]*)\s*({unidade_regex})",
                restante, re.IGNORECASE,
            ) if unidade_regex else None
            if padrao:
                componentes[parte["nome"]] = padrao.group(1)
                unidades_componentes[parte["nome"]] = padrao.group(2)
        esperados = spec.get("componentes", [])
        if esperados and len(componentes) == len(esperados):
            unidade_composta = " + ".join(dict.fromkeys(unidades_componentes.values()))
            return _resultado(campo, arquivo, OK, pagina, valor,
                              unidade=unidade_composta or None,
                              motivo=None, componentes=componentes,
                              unidades_componentes=unidades_componentes)
        if not NUM_RE.search(restante):
            return _resultado(campo, arquivo, AUSENTE, pagina, "",
                              unidade=restante.strip() or None,
                              motivo="valor composto ausente")
        return _resultado(campo, arquivo, AMBIGUO, pagina, valor,
                          motivo="valor composto incompleto ou não reconhecido",
                          componentes=componentes or None)

    sufixo_match = re.search(r"\(([^()]*)\)\s*$", valor)
    sufixo = sufixo_match.group(1).strip() if sufixo_match else None
    principal = valor[:sufixo_match.start()].strip() if sufixo_match else valor.strip()
    if spec.get("padrao_valor"):
        match = re.search(spec["padrao_valor"], valor, re.IGNORECASE)
        if not match:
            return _resultado(campo, arquivo, AMBIGUO, pagina,
                              motivo="valor não corresponde ao padrão configurado")
        return _resultado(campo, arquivo, OK, pagina, match.group(1).strip())
    if tipo == "texto":
        return _resultado(campo, arquivo, OK, pagina, valor, sufixo=sufixo)

    numeros = list(NUM_RE.finditer(principal))
    if not numeros:
        unidades = spec.get("unidades") or {}
        unidade_compacta = re.sub(r"\s+", "", dobrar(principal)).strip()
        unidade = next(
            (u for u in unidades
             if re.sub(r"\s+", "", dobrar(u)).strip() == unidade_compacta),
            None,
        )
        if unidade:
            return _resultado(campo, arquivo, AUSENTE, pagina, "",
                              unidade or principal.strip(), "unidade sem valor")
        if principal.strip().lower() in TOKENS_AUSENTE:
            return _resultado(campo, arquivo, AUSENTE, pagina, principal,
                              motivo="valor vazio no laudo")
        return _resultado(campo, arquivo, AMBIGUO, pagina, valor,
                          motivo="valor não numérico")
    if len(numeros) != 1:
        return _resultado(campo, arquivo, AMBIGUO, pagina, valor,
                          motivo="mais de um número")
    m = numeros[0]
    if principal[:m.start()].strip():
        return _resultado(campo, arquivo, AMBIGUO, pagina, valor,
                          motivo="texto antes do número")
    token = m.group().rstrip(".,")
    unidade = principal[m.start() + len(token):].strip()
    if not token:
        return _resultado(campo, arquivo, AUSENTE, pagina, "",
                          unidade, "unidade sem valor")
    return _resultado(campo, arquivo, OK, pagina, token, unidade,
                      sufixo=sufixo)


def _extrair_campo(campo: str, spec: dict[str, Any], paginas: list[str],
                   arquivo: str, separador: str, layout: dict[str, Any],
                   palavras: Sequence[Sequence[Word]] | None,
                   associacoes: dict[str, list[Associacao]]) -> FieldResult:
    modo = spec.get("modo", "dois_pontos")
    if modo == "posicao":
        return _extrair_posicao(campo, spec, arquivo, palavras)
    if modo == "posicao_relativa":
        if palavras is None:
            modo = spec.get("modo_texto")
            if modo is None:
                return _resultado(campo, arquivo, AMBIGUO,
                                  motivo="palavras com posição não disponíveis")
        else:
            achados_relativos = associacoes.get(campo, [])
            if not achados_relativos:
                return _resultado(campo, arquivo, NAO_ENCONTRADO,
                                  motivo="rótulo não encontrado")
            primeiro = achados_relativos[0]
            if any(a.motivo for a in achados_relativos) or len(achados_relativos) > 1:
                return _resultado(campo, arquivo, AMBIGUO, primeiro.pagina,
                                  motivo="mais de uma associação posicional plausível")
            return _interpretar_valor(campo, spec, arquivo, primeiro.pagina,
                                      primeiro.valor or "")
    linhas = _linhas_no_escopo(paginas, layout, campo, spec)
    if modo == "tabela_espacos":
        padrao = _padrao_tabela(spec["rotulos"])
        linhas = _unir_rotulos_quebrados(linhas, spec["rotulos"])
    elif modo == "dois_pontos":
        padrao = _padrao(spec["rotulos"], spec.get("separador", separador))
    else:
        raise ValueError(f"modo de extração desconhecido: {modo}")
    achados = _achar(linhas, padrao)
    if not achados:
        return _resultado(campo, arquivo, NAO_ENCONTRADO, motivo="rótulo não encontrado")
    if layout.get("proteger_identidade"):
        proibidos = re.compile(
            r"(?<!\w)(?:cpf|endereco|responsavel|proprietario|tutor|"
            r"profissional|crmv|telefone|e-?mail)\s*[:=]"
            r"|[\w.+-]+@[\w.-]+"
            r"|\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"
        )
        if any(proibidos.search(dobrar(valor)) for _, valor in achados):
            return _resultado(campo, arquivo, AMBIGUO, achados[0][0],
                              motivo="associação contém dados de identificação")
    distintos = {re.sub(r"\s+", " ", dobrar(v)) for _, v in achados}
    pagina, valor = achados[0]
    if len(distintos) > 1:
        return _resultado(campo, arquivo, AMBIGUO, pagina,
                          None if layout.get("proteger_identidade") else valor,
                          motivo="rótulo repetido com valores diferentes")
    if spec.get("multilinha"):
        linhas_campo = linhas
        outros = [
            _padrao(outra["rotulos"], outra.get("separador", separador))
            for nome, outra in layout["campos"].items()
            if nome != campo and outra.get("secao") == spec.get("secao")
            and outra.get("modo", "dois_pontos") == "dois_pontos"
        ]
        indice = next(
            (i for i, (n, linha) in enumerate(linhas_campo)
             if n == pagina and padrao.match(dobrar(linha))),
            None,
        )
        if indice is not None:
            conteudo = [valor] if valor else []
            for _, linha in linhas_campo[indice + 1:]:
                if linha == "\x00" or any(p.match(dobrar(linha)) for p in outros):
                    break
                if linha.strip():
                    conteudo.append(linha.strip())
            valor = "\n".join(conteudo).strip()
    return _interpretar_valor(
        campo, spec, arquivo, pagina, valor,
    )


def extrair_campos(paginas: list[str], layout: dict[str, Any],
                   arquivo: str,
                   palavras: Sequence[Sequence[Word]] | None = None) -> dict[str, FieldResult]:
    """Aplica as regras do layout ao texto já lido (testável sem PDF)."""
    sep = layout.get("separador", r"\s*[:=]\s*")
    relativas = associar(palavras, layout) if palavras is not None and any(
        spec.get("modo") == "posicao_relativa"
        for spec in layout["campos"].values()
    ) else {}
    return {nome: _extrair_campo(nome, spec, paginas, arquivo, sep, layout, palavras, relativas)
            for nome, spec in layout["campos"].items()}


def extrair_pdf(caminho: Path, layout: dict[str, Any] | None = None) -> dict[str, FieldResult]:
    caminho = Path(caminho)
    try:
        with pdfplumber.open(caminho) as pdf:
            paginas = [(p.extract_text() or "") for p in pdf.pages]
            palavras = [p.extract_words(y_tolerance=1) for p in pdf.pages]
    except Exception as exc:
        raise ExtractionError(f"PDF ilegível ({type(exc).__name__})") from exc
    if not any(p.strip() for p in paginas):
        raise NoTextLayerError("PDF sem camada de texto")
    layout = layout or carregar_layout_por_tipo(detectar_tipo_documento(paginas))
    return extrair_campos(paginas, layout, caminho.name, palavras)
