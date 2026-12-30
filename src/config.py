"""Carregamento de configuração (YAML)."""
from __future__ import annotations

from pathlib import Path
from typing import Any
import unicodedata

import yaml

RAIZ = Path(__file__).resolve().parent.parent
CONFIG = RAIZ / "config"


def carregar_yaml(caminho: Path) -> dict[str, Any]:
    """Lê um YAML; arquivo vazio vira dict vazio."""
    with open(caminho, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def carregar_layout(caminho: Path | None = None) -> dict[str, Any]:
    return carregar_yaml(caminho or CONFIG / "layout_eco.yaml")


def carregar_layouts() -> dict[str, dict[str, Any]]:
    """Carrega os layouts documentais disponíveis."""
    return {
        caminho.stem.removeprefix("layout_"): carregar_yaml(caminho)
        for caminho in sorted(CONFIG.glob("layout_*.yaml"))
    }


def detectar_tipo_documento(paginas: list[str]) -> str:
    """Detecta um tipo apenas quando suas assinaturas YAML são inequívocas."""
    texto = "\n".join(paginas)
    normalizado = _sem_acento(texto)
    encontrados = []
    for tipo, layout in carregar_layouts().items():
        assinaturas = layout.get("assinaturas", [])
        if assinaturas and all(
            _sem_acento(assinatura) in normalizado
            for assinatura in assinaturas
        ):
            encontrados.append(tipo)
    if len(encontrados) != 1:
        raise ValueError(
            "tipo de documento não detectado de forma inequívoca"
            if not encontrados else "assinaturas compatíveis com mais de um tipo"
        )
    return encontrados[0]


def _sem_acento(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", texto).lower()
        if not unicodedata.combining(c)
    )


def carregar_layout_por_tipo(tipo: str) -> dict[str, Any]:
    """Carrega o layout pelo tipo documental detectado."""
    layouts = carregar_layouts()
    try:
        return layouts[tipo.lower()]
    except KeyError as exc:
        raise ValueError(f"tipo documental sem layout: {tipo}") from exc


def carregar_limites(caminho: Path | None = None) -> dict[str, Any]:
    return carregar_yaml(caminho or CONFIG / "limites.yaml")


def carregar_colunas(caminho: Path | None = None) -> dict[str, str]:
    return carregar_yaml(caminho or CONFIG / "colunas.yaml")
