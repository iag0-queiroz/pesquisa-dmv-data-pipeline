"""Chave de ligação: identificador do documento -> animal_id (DVM000001).
Este banco liga o código do estudo à identidade real. Fica LOCAL, fora do repositório,
separado do banco de pesquisa e com acesso restrito. Pseudonimização não é anonimização.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from src.extraction.extractor import dobrar


def conectar(caminho: Path) -> sqlite3.Connection:
    Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(caminho)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS chave ("
        "n INTEGER PRIMARY KEY AUTOINCREMENT, identificador TEXT UNIQUE NOT NULL)"
    )
    return conn


def normalizar_identificador(bruto: str) -> str:
    return re.sub(r"\s+", " ", dobrar(bruto)).strip().upper()


def obter_ou_criar_animal_id(conn: sqlite3.Connection, bruto: str) -> str:
    ident = normalizar_identificador(bruto)
    conn.execute("INSERT OR IGNORE INTO chave(identificador) VALUES (?)", (ident,))
    conn.commit()
    n = conn.execute("SELECT n FROM chave WHERE identificador=?", (ident,)).fetchone()[0]
    return f"DVM{n:06d}"