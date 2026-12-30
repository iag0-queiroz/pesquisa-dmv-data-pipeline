"""Processamento em lote de uma pasta local de PDFs de ECO.

O programa só lê arquivos locais. Nunca faz login, nunca guarda senha.
Uso:
    python -m src.ingestion.batch --entrada examples --saida saida
    (dados reais: --entrada de uma pasta FORA do repositório e --chave fora do repositório)
"""
from __future__ import annotations

import argparse
import hashlib
import logging
from pathlib import Path
from typing import Any

from src import __version__  # noqa: F401
from src.config import carregar_colunas, carregar_layout, carregar_limites
from src.database import animal_key, export, store
from src.extraction.extractor import OK, ExtractionError, extrair_pdf
from src.normalization.normalize import normalizar_documento, pendencias_obrigatorias
from src.quality.report import escrever_relatorio, montar_relatorio, versao_codigo

log = logging.getLogger("pipeline")


def hash_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def _processar_um(caminho: Path, hash_: str, layout: dict[str, Any], limites: dict[str, Any],
                  conn: Any, chave: Any, versao: str) -> dict[str, Any]:
    brutos = extrair_pdf(caminho, layout)
    normas = normalizar_documento(brutos, layout, limites)
    ident = layout.get("identificador")
    ficha = normas.pop(ident) if ident else None
    animal_id = (
        animal_key.obter_ou_criar_animal_id(chave, str(ficha.raw))
        if ficha is not None and ficha.status == OK else None
    )
    pend = pendencias_obrigatorias(
        {**normas, **({ident: ficha} if ident and ficha else {})}, layout)
    persistentes = {
        campo: resultado for campo, resultado in normas.items()
        if layout["campos"][campo].get("persistir_pesquisa", True)
    }
    store.gravar_documento(conn, hash_, caminho.name, layout["tipo_documento"],
                           animal_id, versao, persistentes)
    status = {}
    for n in normas.values():
        status[n.status] = status.get(n.status, 0) + 1
    valida = bool(ident) and animal_id is not None and not pend and status.get("ambiguo", 0) == 0
    return {"resultado": "processado", "status_campos": status, "valida": valida}


def processar_pasta(entrada: Path, saida: Path, chave_db: Path,
                    layout: dict[str, Any] | None = None,
                    limites: dict[str, Any] | None = None,
                    colunas: dict[str, str] | None = None) -> dict[str, Any]:
    layout = layout or carregar_layout()
    limites = carregar_limites() if limites is None else limites
    colunas = colunas or carregar_colunas()
    saida.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", force=True,
                        handlers=[logging.FileHandler(saida / "processamento.log", encoding="utf-8"),
                                  logging.StreamHandler()])
    conn, chave = store.conectar(saida / "pesquisa.db"), animal_key.conectar(chave_db)
    versao, vistos, eventos = versao_codigo(), set(), []
    ja = store.hashes_processados(conn)
    for caminho in sorted(Path(entrada).glob("*.pdf")):
        ev: dict[str, Any] = {"arquivo": caminho.name, "hash": None, "motivo": None}
        try:
            ev["hash"] = hash_ = hash_arquivo(caminho)
            if hash_ in vistos:
                ev["resultado"] = "duplicado"
            elif hash_ in ja:
                ev["resultado"] = "ja_processado"
            else:
                ev.update(_processar_um(caminho, hash_, layout, limites, conn, chave, versao))
            vistos.add(hash_)
        except ExtractionError as exc:
            ev.update(resultado="falha", motivo=str(exc))
            store.registrar_falha(conn, ev["hash"] or "", caminho.name, type(exc).__name__, str(exc))
        except Exception as exc:  # um arquivo ruim não derruba o lote
            ev.update(resultado="falha", motivo=f"erro inesperado ({type(exc).__name__})")
            store.registrar_falha(conn, ev["hash"] or caminho.name, caminho.name,
                                  type(exc).__name__, ev["motivo"])
        log.info("%s %s %s", caminho.name, ev["resultado"], ev["motivo"] or "")
        eventos.append(ev)
    export.gerar_saidas(conn, layout, colunas, saida)
    relatorio = montar_relatorio(eventos)
    escrever_relatorio(relatorio, saida)
    relatorio["eventos"] = eventos
    return relatorio


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--entrada", required=True, type=Path)
    ap.add_argument("--saida", default=Path("saida"), type=Path)
    ap.add_argument("--chave", default=Path("chave_local/chave.db"), type=Path,
                    help="banco local que liga animal_id à identidade; fora do repositório")
    a = ap.parse_args()
    r = processar_pasta(a.entrada, a.saida, a.chave)
    print({k: v for k, v in r.items() if k != "eventos"})
