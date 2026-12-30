"""Banco de pesquisa (SQLite). Reprocessar o mesmo arquivo (hash) não duplica linhas."""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from src.normalization.normalize import NormField

SCHEMA = """
CREATE TABLE IF NOT EXISTS documentos (
  hash TEXT PRIMARY KEY, arquivo TEXT, tipo_exame TEXT, animal_id TEXT,
  processado_em TEXT, versao TEXT);
CREATE TABLE IF NOT EXISTS campos (
  hash TEXT, campo TEXT, raw TEXT, valor, unidade TEXT, status TEXT,
  pagina INTEGER, motivo TEXT, PRIMARY KEY (hash, campo));
CREATE TABLE IF NOT EXISTS falhas (
  hash TEXT PRIMARY KEY, arquivo TEXT, tipo TEXT, mensagem TEXT, ocorrido_em TEXT);
"""


def conectar(caminho: Path) -> sqlite3.Connection:
    Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(caminho)
    conn.executescript(SCHEMA)
    return conn


def hashes_processados(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT hash FROM documentos")}


def gravar_documento(conn: sqlite3.Connection, hash_: str, arquivo: str, tipo: str,
                     animal_id: str | None, versao: str,
                     normas: dict[str, NormField]) -> None:
    agora = datetime.now().isoformat(timespec="seconds")
    with conn:
        conn.execute("INSERT OR REPLACE INTO documentos VALUES (?,?,?,?,?,?)",
                     (hash_, arquivo, tipo, animal_id, agora, versao))
        for n in normas.values():
            conn.execute("INSERT OR REPLACE INTO campos VALUES (?,?,?,?,?,?,?,?)",
                         (hash_, n.campo, n.raw, n.valor, n.unidade, n.status,
                          n.pagina, n.motivo))
        conn.execute("DELETE FROM falhas WHERE hash=?", (hash_,))


def registrar_falha(conn: sqlite3.Connection, hash_: str, arquivo: str,
                    tipo: str, mensagem: str) -> None:
    agora = datetime.now().isoformat(timespec="seconds")
    with conn:
        conn.execute("INSERT OR REPLACE INTO falhas VALUES (?,?,?,?,?)",
                     (hash_, arquivo, tipo, mensagem, agora))
