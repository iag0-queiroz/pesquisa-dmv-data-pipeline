"""Saídas: xlsx (com destaque e aba Revisão) e CSV. O SQLite já é a saída do store."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

AMARELO = PatternFill("solid", fgColor="FFF2CC")   # ambiguo
LARANJA = PatternFill("solid", fgColor="F8CBAD")   # ausente
CINZA = PatternFill("solid", fgColor="D9D9D9")     # nao_encontrado
PREENCHIMENTO = {"ambiguo": AMARELO, "ausente": LARANJA, "nao_encontrado": CINZA}


def _campos_saida(layout: dict[str, Any]) -> list[str]:
    ident = layout.get("identificador")
    return [c for c in layout["campos"] if c != ident]


def montar_linhas(conn: sqlite3.Connection, layout: dict[str, Any]) -> list[dict[str, Any]]:
    """Uma linha por documento: valores, brutos e status por campo."""
    docs = pd.read_sql("SELECT * FROM documentos ORDER BY arquivo", conn)
    campos = pd.read_sql("SELECT * FROM campos", conn)
    por_doc = {h: g.set_index("campo") for h, g in campos.groupby("hash")}
    linhas = []
    for d in docs.itertuples():
        linha: dict[str, Any] = {"animal_id": d.animal_id, "arquivo": d.arquivo,
                                 "tipo_exame": d.tipo_exame, "_campos": {}}
        g = por_doc.get(d.hash)
        for c in _campos_saida(layout):
            if g is not None and c in g.index:
                r = g.loc[c]
                linha["_campos"][c] = {k: (None if pd.isna(r[k]) else r[k])
                                       for k in ("valor", "raw", "status", "pagina", "motivo")}
        linhas.append(linha)
    return linhas


def _celula(info: dict[str, Any]) -> Any:
    if info["status"] == "ok":
        return info["valor"]
    if info["status"] == "ambiguo":
        return info["raw"]
    return None


def gerar_xlsx(linhas: list[dict[str, Any]], layout: dict[str, Any],
               colunas: dict[str, str], destino: Path) -> None:
    campos = _campos_saida(layout)
    cab = [colunas.get(k, k) for k in ["animal_id", "arquivo", "tipo_exame"] + campos]
    wb = Workbook()
    ws = wb.active
    ws.title = "Dados"
    ws.append(cab)
    rev = wb.create_sheet("Revisão")
    rev.append(["arquivo", "pagina", "campo", "valor_extraido", "status", "motivo"])
    for c in list(ws[1]) + list(rev[1]):
        c.font = Font(bold=True)
    for lin in linhas:
        ws.append([lin["animal_id"], lin["arquivo"], lin["tipo_exame"]] +
                  [_celula(lin["_campos"][c]) if c in lin["_campos"] else None for c in campos])
        n = ws.max_row
        if not lin["animal_id"]:
            ws.cell(n, 1).fill = AMARELO
            rev.append([lin["arquivo"], None, "animal_id", None, "pendente",
                        "identificador não extraído"])
        for j, c in enumerate(campos, start=4):
            info = lin["_campos"].get(c)
            if info and info["status"] in PREENCHIMENTO:
                ws.cell(n, j).fill = PREENCHIMENTO[info["status"]]
                pagina = None if info["pagina"] is None else int(info["pagina"])
                rev.append([lin["arquivo"], pagina, c, info["raw"],
                            info["status"], info["motivo"]])
    for aba in (ws, rev):
        for col in aba.columns:
            aba.column_dimensions[col[0].column_letter].width = 22
    destino.parent.mkdir(parents=True, exist_ok=True)
    wb.save(destino)


def gerar_csv(linhas: list[dict[str, Any]], layout: dict[str, Any], destino: Path) -> None:
    registros = []
    for lin in linhas:
        reg: dict[str, Any] = {k: lin[k] for k in ("animal_id", "arquivo", "tipo_exame")}
        for c in _campos_saida(layout):
            info = lin["_campos"].get(c)
            reg[c] = info["valor"] if info and info["status"] == "ok" else None
            reg[f"{c}_status"] = info["status"] if info else "nao_encontrado"
        registros.append(reg)
    pd.DataFrame(registros).to_csv(destino, index=False, encoding="utf-8")


def gerar_saidas(conn: sqlite3.Connection, layout: dict[str, Any],
                 colunas: dict[str, str], saida: Path) -> dict[str, Path]:
    linhas = montar_linhas(conn, layout)
    saida.mkdir(parents=True, exist_ok=True)
    xlsx, csv = saida / "dados_dmv.xlsx", saida / "dados_dmv.csv"
    gerar_xlsx(linhas, layout, colunas, xlsx)
    gerar_csv(linhas, layout, csv)
    return {"xlsx": xlsx, "csv": csv}
