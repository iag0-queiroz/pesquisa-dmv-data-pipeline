"""Normalização e validação técnica. Sem faixas clínicas: limites vêm de YAML."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from src.extraction.extractor import AMBIGUO, OK, FieldResult, dobrar


@dataclass
class NormField:
    campo: str
    valor: float | str | None
    unidade: str | None
    status: str
    raw: str | None
    arquivo: str
    pagina: int | None
    motivo: str | None = None


def parse_numero(token: str) -> tuple[float | None, str | None]:
    """'1,82' -> 1.82. Aceita no máximo um separador decimal; senão é ambíguo.

    Risco conhecido: '1.234' é lido como 1,234 (decimal). Cobrir no M13.
    """
    t = token.strip()
    if re.fullmatch(r"[-+]?\d+", t):
        return float(t), None
    if re.fullmatch(r"[-+]?\d+[.,]\d+", t):
        return float(t.replace(",", ".")), None
    return None, "formato numérico ambíguo (separadores)"


def _com(res: FieldResult, **kw: Any) -> NormField:
    base = dict(campo=res.campo, valor=None, unidade=None, status=res.status,
                raw=res.raw, arquivo=res.arquivo, pagina=res.pagina, motivo=res.motivo)
    base.update(kw)
    return NormField(**base)


def normalizar_campo(res: FieldResult, spec: dict[str, Any],
                     limites: dict[str, Any] | None = None) -> NormField:
    """Converte o resultado bruto em valor tipado e unidade canônica."""
    if res.status != OK:
        return _com(res)
    if spec.get("tipo") == "texto":
        return _com(res, valor=res.raw)
    valor, erro = parse_numero(res.raw or "")
    if valor is None:
        return _com(res, status=AMBIGUO, motivo=erro)
    unidades = {dobrar(k): float(v) for k, v in (spec.get("unidades") or {}).items()}
    u = dobrar(res.unidade_raw or "").strip().strip(".")
    if u == "":
        if spec.get("unidade_obrigatoria"):
            return _com(res, status=AMBIGUO, motivo="unidade ausente")
        fator = 1.0
    elif u in unidades:
        fator = unidades[u]
    else:
        return _com(res, status=AMBIGUO, motivo="unidade desconhecida")
    valor = round(valor * fator, 6)
    lim = (limites or {}).get(res.campo) or {}
    if ("min" in lim and valor < lim["min"]) or ("max" in lim and valor > lim["max"]):
        return _com(res, valor=valor, unidade=spec.get("unidade_canonica") or None,
                    status=AMBIGUO, motivo="fora do limite técnico")
    return _com(res, valor=valor, unidade=spec.get("unidade_canonica") or None)


def normalizar_documento(resultados: dict[str, FieldResult], layout: dict[str, Any],
                         limites: dict[str, Any] | None = None) -> dict[str, NormField]:
    return {nome: normalizar_campo(res, layout["campos"][nome], limites)
            for nome, res in resultados.items()}


def pendencias_obrigatorias(normas: dict[str, NormField],
                            layout: dict[str, Any]) -> list[tuple[str, str]]:
    """Campos obrigatórios que não estão `ok`."""
    return [(n, normas[n].motivo or normas[n].status)
            for n, spec in layout["campos"].items()
            if spec.get("obrigatorio") and normas[n].status != OK]
