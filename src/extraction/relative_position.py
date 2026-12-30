"""Associação geométrica relativa de rótulos e valores em PDFs com texto."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Sequence


Word = dict[str, Any]


@dataclass(frozen=True)
class Rotulo:
    campo: str
    pagina: int
    secao: str | None
    indices: tuple[int, ...]
    x0: float
    x1: float
    top: float


@dataclass(frozen=True)
class Associacao:
    pagina: int
    valor: str | None
    motivo: str | None = None


def _dobrar(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto).casefold()
                   if not unicodedata.combining(c))


def _token(texto: str) -> str:
    return _dobrar(texto).strip().rstrip(":")


def _linhas(palavras: Sequence[Word], tolerancia: float) -> list[list[int]]:
    linhas: list[list[int]] = []
    for i in sorted(range(len(palavras)), key=lambda n: (float(palavras[n]["top"]),
                                                          float(palavras[n]["x0"]))):
        if not linhas or abs(float(palavras[i]["top"]) -
                             float(palavras[linhas[-1][0]]["top"])) > tolerancia:
            linhas.append([])
        linhas[-1].append(i)
    for linha in linhas:
        linha.sort(key=lambda i: float(palavras[i]["x0"]))
    return linhas


def _titulo(texto: str) -> str:
    return re.sub(r"\s+", " ", _dobrar(texto).strip().rstrip(":")).replace("–", "-").replace("—", "-")


def _encontrar_rotulos(palavras: Sequence[Word], pagina: int,
                       layout: dict[str, Any], tolerancia_linha: float,
                       espaco_minimo: float) -> tuple[list[Rotulo], dict[int, str | None]]:
    secoes = {
        _titulo(titulo): secao.get("chave", secao["titulo"])
        for secao in layout.get("secoes", [])
        for titulo in [secao["titulo"], *secao.get("variantes", [])]
    }
    rotulos_por_secao: dict[str | None, list[tuple[list[str], str]]] = {}
    for campo, spec in layout["campos"].items():
        if spec.get("modo") != "posicao_relativa":
            continue
        for rotulo in spec["rotulos"]:
            tokens = [_token(t) for t in rotulo.split()]
            rotulos_por_secao.setdefault(spec.get("secao"), []).append((tokens, campo))
    for rotulos in rotulos_por_secao.values():
        rotulos.sort(key=lambda r: len(r[0]), reverse=True)

    encontrados: list[Rotulo] = []
    secoes_palavras: dict[int, str | None] = {}
    secao_atual = next(
        (secao.get("chave", secao["titulo"]) for secao in layout.get("secoes", [])
         if pagina == 1 and secao.get("inicio_documento")),
        None,
    )
    for linha in _linhas(palavras, tolerancia_linha):
        texto = " ".join(str(palavras[i]["text"]) for i in linha)
        titulo = _titulo(texto)
        if titulo in secoes:
            secao_atual = secoes[titulo]
            continue
        for i in linha:
            secoes_palavras[i] = secao_atual
        opcoes = rotulos_por_secao.get(secao_atual, []) + rotulos_por_secao.get(None, [])
        j = 0
        while j < len(linha):
            encontrou = False
            for tokens, campo in opcoes:
                indices = linha[j:j + len(tokens)]
                if len(indices) != len(tokens) or [
                    _token(str(palavras[i]["text"])) for i in indices
                ] != tokens:
                    continue
                ultimo = palavras[indices[-1]]
                seguinte = palavras[linha[j + len(tokens)]] if j + len(tokens) < len(linha) else None
                if (seguinte is not None and not str(ultimo["text"]).endswith(":")
                        and float(seguinte["x0"]) - float(ultimo["x1"]) < espaco_minimo):
                    continue
                encontrados.append(Rotulo(
                    campo, pagina, secao_atual, tuple(indices),
                    float(palavras[indices[0]]["x0"]), float(ultimo["x1"]),
                    float(palavras[indices[0]]["top"]),
                ))
                j += len(tokens)
                encontrou = True
                break
            if not encontrou:
                j += 1
    return encontrados, secoes_palavras


def associar(paginas_palavras: Sequence[Sequence[Word]],
             layout: dict[str, Any]) -> dict[str, list[Associacao]]:
    """Associa apenas valores geometricamente próximos e não compartilhados."""
    config = layout["posicao_relativa"]
    tolerancia = float(config["tolerancia_vertical"])
    margem_incerta = float(config.get("margem_incerta_vertical", 2 * tolerancia))
    tolerancia_linha = float(config["tolerancia_linha"])
    espaco_minimo = float(config["espaco_minimo_rotulo_valor"])
    distancia_maxima = float(config["distancia_horizontal_maxima"])
    if (tolerancia < 0 or margem_incerta < tolerancia or tolerancia_linha < 0
            or espaco_minimo < 0 or distancia_maxima <= 0):
        raise ValueError("configuração inválida de posição relativa")

    resultado: dict[str, list[Associacao]] = {}
    for pagina, palavras in enumerate(paginas_palavras, 1):
        rotulos, secoes = _encontrar_rotulos(
            palavras, pagina, layout, tolerancia_linha, espaco_minimo)
        indices_rotulos = {i for rotulo in rotulos for i in rotulo.indices}
        candidatos: list[list[int]] = []
        truncados: list[bool] = []
        for rotulo in rotulos:
            proximo_rotulo = min(
                (outro.x0 for outro in rotulos
                 if outro.secao == rotulo.secao and outro.x0 >= rotulo.x1
                 and abs(outro.top - rotulo.top) <= tolerancia),
                default=float("inf"),
            )
            limite = min(proximo_rotulo, rotulo.x1 + distancia_maxima)
            palavras_possiveis = [
                i for i, palavra in enumerate(palavras)
                if i not in indices_rotulos and secoes.get(i) == rotulo.secao
                and i in secoes and float(palavra["x0"]) >= rotulo.x1
                and float(palavra["x0"]) < proximo_rotulo
                and abs(float(palavra["top"]) - rotulo.top) <= tolerancia
            ]
            candidatos.append([
                i for i in palavras_possiveis if float(palavras[i]["x1"]) <= limite
            ])
            truncados.append(any(float(palavras[i]["x1"]) > limite
                                 for i in palavras_possiveis))

        for numero, rotulo in enumerate(rotulos):
            indices = candidatos[numero]
            compartilhados = any(
                set(indices).intersection(outros)
                for j, outros in enumerate(candidatos) if j != numero
            )
            linhas_proximas = any(
                outro.secao == rotulo.secao and outro.campo != rotulo.campo
                and abs(outro.x0 - rotulo.x0) <= espaco_minimo
                and tolerancia_linha < abs(outro.top - rotulo.top) <= 2 * tolerancia
                for outro in rotulos
            )
            proximidade_incerta = not indices and any(
                i not in indices_rotulos and secoes.get(i) == rotulo.secao
                and i in secoes and float(palavra["x0"]) >= rotulo.x1
                and float(palavra["x0"]) <= rotulo.x1 + distancia_maxima
                and tolerancia < abs(float(palavra["top"]) - rotulo.top) <= margem_incerta
                for i, palavra in enumerate(palavras)
            )
            grupos = _linhas([palavras[i] for i in indices], tolerancia_linha)
            if (compartilhados or linhas_proximas or proximidade_incerta
                    or len(grupos) > 1 or truncados[numero]):
                associacao = Associacao(pagina, None, "mais de uma associação posicional plausível")
            else:
                valor = " ".join(
                    str(palavras[i]["text"])
                    for i in sorted(indices, key=lambda n: float(palavras[n]["x0"]))
                ).strip()
                associacao = Associacao(pagina, valor)
            resultado.setdefault(rotulo.campo, []).append(associacao)
    return resultado
