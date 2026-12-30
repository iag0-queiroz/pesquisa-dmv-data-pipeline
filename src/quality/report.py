"""Relatório de qualidade por execução. Só contagens e tipos, nunca valores."""
from __future__ import annotations

import json
import subprocess
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from src import __version__


def versao_codigo() -> str:
    try:
        h = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                           text=True, timeout=5, cwd=Path(__file__).parent).stdout.strip()
    except Exception:
        h = ""
    return f"{__version__}+{h}" if h else __version__


def montar_relatorio(eventos: list[dict[str, Any]]) -> dict[str, Any]:
    por_resultado = Counter(e["resultado"] for e in eventos)
    processados = [e for e in eventos if e["resultado"] == "processado"]
    pend = Counter()
    for e in processados:
        pend.update(e.get("status_campos", {}))
    return {
        "executado_em": datetime.now().isoformat(timespec="seconds"),
        "versao_codigo": versao_codigo(),
        "arquivos_na_pasta": len(eventos),
        "processados": por_resultado["processado"],
        "ja_processados_antes": por_resultado["ja_processado"],
        "duplicados_na_pasta": por_resultado["duplicado"],
        "falhas": por_resultado["falha"],
        "tipos_de_falha": dict(Counter(e["motivo"] for e in eventos if e["resultado"] == "falha")),
        "linhas_validas": sum(1 for e in processados if e["valida"]),
        "linhas_com_pendencia": sum(1 for e in processados if not e["valida"]),
        "campos_por_status": {k: pend[k] for k in ("ok", "ausente", "nao_encontrado", "ambiguo")},
    }


def escrever_relatorio(rel: dict[str, Any], saida: Path) -> None:
    (saida / "relatorio_qualidade.json").write_text(
        json.dumps(rel, ensure_ascii=False, indent=2), encoding="utf-8")
    linhas = ["# Relatório de qualidade da execução", ""]
    linhas += [f"- {k}: {v}" for k, v in rel.items()]
    linhas += ["", "Linha válida = sem pendência obrigatória e sem campo ambíguo."]
    (saida / "relatorio_qualidade.md").write_text("\n".join(linhas), encoding="utf-8")
