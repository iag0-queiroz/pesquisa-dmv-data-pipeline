"""Monta uma planilha local de revisão para lotes ECO, ECG e requisições."""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
import tempfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import CONFIG, carregar_layout_por_tipo, carregar_yaml
from src.database import animal_key
from src.extraction.extractor import AMBIGUO, OK, FieldResult, extrair_pdf, dobrar

RAIZ = Path(__file__).resolve().parent.parent
IDENTIDADE_LOCAL = {
    "eco": ("nome_paciente", "responsavel"),
    "ecg": ("nome_animal", "proprietario"),
    "requisicao": ("nome_animal_vinculo", "tutor_vinculo"),
}
DEMOGRAFIA = ("especie", "raca", "idade", "peso", "sexo")
CABECALHO = PatternFill("solid", fgColor="1F4E78")
FONTE_CABECALHO = Font(bold=True, color="FFFFFF")
COR_STATUS = {
    "ambiguo": PatternFill("solid", fgColor="FFF2CC"),
    "ausente": PatternFill("solid", fgColor="F8CBAD"),
    "nao_encontrado": PatternFill("solid", fgColor="D9D9D9"),
}


@dataclass
class Documento:
    ref: str
    modalidade: str
    campos: dict[str, FieldResult]
    par: tuple[str, str] | None = None
    identificacao_provisoria: str | None = None
    animal_id: str | None = None
    status_vinculo: str = "pendente_vinculo"


class FalhaLote(ValueError):
    """Um ou mais PDFs não puderam ser processados com segurança."""


def _normalizar_nome(valor: str) -> str:
    return re.sub(r"\s+", " ", dobrar(valor)).strip()


def _par_identidade(campos: dict[str, FieldResult],
                    modalidade: str) -> tuple[str, str] | None:
    nome_campo, tutor_campo = IDENTIDADE_LOCAL[modalidade]
    nome, tutor = campos.get(nome_campo), campos.get(tutor_campo)
    if (nome is None or tutor is None or nome.status != OK or tutor.status != OK
            or not nome.raw or not tutor.raw):
        return None
    nome_normalizado = _normalizar_nome(nome.raw)
    tutor_normalizado = _normalizar_nome(tutor.raw)
    if not nome_normalizado or not tutor_normalizado:
        return None
    return nome_normalizado, tutor_normalizado


def _rotulo_provisorio(campos: dict[str, FieldResult],
                       modalidade: str) -> str | None:
    nome_campo, tutor_campo = IDENTIDADE_LOCAL[modalidade]
    nome, tutor = campos.get(nome_campo), campos.get(tutor_campo)
    if (nome is None or tutor is None or nome.status != OK or tutor.status != OK
            or not nome.raw or not tutor.raw):
        return None
    return f"{nome.raw.strip()} - {tutor.raw.strip()}"


def _hash_arquivo(caminho: Path) -> str:
    digest = hashlib.sha256()
    with caminho.open("rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1 << 20), b""):
            digest.update(bloco)
    return digest.hexdigest()


def _ler_pasta(pasta: Path, modalidade: str) -> tuple[list[Documento], int]:
    if not pasta.is_dir():
        raise ValueError("pasta de entrada inválida")
    caminhos = sorted(
        p for p in pasta.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"
    )
    if not caminhos:
        raise ValueError("pasta sem PDFs")

    layout = carregar_layout_por_tipo(modalidade)
    documentos: list[Documento] = []
    hashes: set[str] = set()
    duplicados = 0
    falhas = 0
    for caminho in caminhos:
        try:
            digest = _hash_arquivo(caminho)
            if digest in hashes:
                duplicados += 1
                continue
            campos = extrair_pdf(caminho, layout)
            hashes.add(digest)
            documento = Documento(
                f"{modalidade.upper()}-{digest}",
                modalidade.upper(),
                campos,
            )
            documento.par = _par_identidade(campos, modalidade)
            documento.identificacao_provisoria = _rotulo_provisorio(
                campos, modalidade)
            documentos.append(documento)
        except Exception:
            falhas += 1
    if falhas:
        raise FalhaLote(f"{falhas} PDF(s) falharam; nenhum XLSX foi criado")
    return documentos, duplicados


def _vincular_requisicoes(requisicoes: list[Documento],
                          exames: list[Documento],
                          chave: Any) -> None:
    ids_por_par: dict[tuple[str, str], set[str]] = defaultdict(set)
    for requisicao in requisicoes:
        codigo = requisicao.campos.get("codigo_animal")
        if codigo is not None and codigo.status == OK and codigo.raw:
            requisicao.animal_id = animal_key.obter_ou_criar_animal_id(
                chave, codigo.raw)
            requisicao.status_vinculo = "codigo_extraido"
            if requisicao.par:
                ids_por_par[requisicao.par].add(requisicao.animal_id)
        elif requisicao.par:
            requisicao.status_vinculo = "provisorio_nome_tutor"

    for requisicao in requisicoes:
        if requisicao.animal_id or not requisicao.par:
            continue
        candidatos = ids_por_par.get(requisicao.par, set())
        if len(candidatos) == 1:
            requisicao.animal_id = next(iter(candidatos))
            requisicao.status_vinculo = "nome_tutor_corrobora_codigo"
        elif len(candidatos) > 1:
            requisicao.status_vinculo = "conflito_de_vinculo"

    for documento in exames:
        candidatos = ids_por_par.get(documento.par, set()) if documento.par else set()
        if len(candidatos) == 1:
            documento.animal_id = next(iter(candidatos))
            documento.status_vinculo = "nome_tutor_corrobora_codigo"
        elif len(candidatos) > 1:
            documento.status_vinculo = "conflito_de_vinculo"
        elif documento.par:
            documento.status_vinculo = "provisorio_nome_tutor"


def _chave_animal(documento: Documento) -> tuple[str, ...]:
    if documento.animal_id:
        return ("id", documento.animal_id)
    if documento.par:
        return ("par", *documento.par)
    return ("documento", documento.ref)


def _valor_demografico(documentos: list[Documento], campo: str) -> tuple[str | None, str]:
    valores = {
        documento.campos[campo].raw
        for documento in documentos
        if campo in documento.campos
        and documento.campos[campo].status == OK
        and documento.campos[campo].raw
    }
    if len(valores) == 1:
        return next(iter(valores)), OK
    if len(valores) > 1:
        return None, AMBIGUO
    return None, "nao_encontrado"


def _aplicar_estilo(planilha: Any, largura_maxima: int = 36) -> None:
    planilha.freeze_panes = "A2"
    planilha.auto_filter.ref = planilha.dimensions
    for celula in planilha[1]:
        celula.fill = CABECALHO
        celula.font = FONTE_CABECALHO
        celula.alignment = Alignment(wrap_text=True, vertical="center")
    for coluna in planilha.columns:
        letra = coluna[0].column_letter
        largura = max(
            (len(str(celula.value or "")) for celula in coluna[:200]),
            default=12,
        )
        planilha.column_dimensions[letra].width = min(
            largura_maxima, max(12, largura + 2))
    planilha.sheet_view.showGridLines = False


def _adicionar_tabela(planilha: Any, nome: str) -> None:
    if planilha.max_row < 2 or planilha.max_column < 1:
        return
    fim = planilha.cell(1, planilha.max_column).column_letter
    tabela = Table(displayName=nome, ref=f"A1:{fim}{planilha.max_row}")
    tabela.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2",
        showFirstColumn=False,
        showLastColumn=False,
        showRowStripes=True,
        showColumnStripes=False,
    )
    planilha.add_table(tabela)


def _gerar_livro(documentos: list[Documento], requisicoes: list[Documento],
                 saida: Path, substituir: bool) -> dict[str, int]:
    if saida.exists() and not substituir:
        raise ValueError("arquivo de saída já existe; use --substituir para atualizar")
    saida.parent.mkdir(parents=True, exist_ok=True)

    sensiveis = set(
        carregar_yaml(CONFIG / "campos_sensiveis.yaml").get("campos", []))
    textuais = set(
        carregar_yaml(CONFIG / "campos_textuais.yaml").get("campos", []))
    todos = requisicoes + documentos

    grupos: dict[tuple[str, ...], list[Documento]] = defaultdict(list)
    for documento in todos:
        grupos[_chave_animal(documento)].append(documento)

    livro = Workbook()
    animais = livro.active
    animais.title = "Animais"
    animais.append([
        "ID animal", "Identificação provisória", "Status do vínculo",
        "Espécie", "Raça", "Idade", "Peso", "Sexo",
        "Documentos ECO", "Documentos ECG", "Requisições",
    ])
    exames = livro.create_sheet("Documentos")
    exames.append([
        "Documento ref", "ID animal", "Identificação provisória",
        "Status do vínculo", "Tipo", "Data",
    ])
    campos_ws = livro.create_sheet("Campos")
    campos_ws.append([
        "Documento ref", "ID animal", "Identificação provisória",
        "Tipo", "Campo", "Valor bruto", "Unidade", "Status", "Página", "Motivo",
    ])
    pendencias = livro.create_sheet("Pendências")
    pendencias.append([
        "Documento ref", "ID animal", "Identificação provisória",
        "Tipo", "Campo", "Status", "Página", "Motivo",
    ])

    por_id: dict[str, list[Documento]] = defaultdict(list)
    for requisicao in requisicoes:
        if requisicao.animal_id:
            por_id[requisicao.animal_id].append(requisicao)

    for chave_grupo, registros in sorted(grupos.items(), key=lambda item: item[0]):
        registro = registros[0]
        animal_id = registro.animal_id
        provisoria = None if animal_id else registro.identificacao_provisoria
        status = (
            "id_por_codigo"
            if animal_id and any(d.modalidade == "REQUISICAO" for d in registros)
            else registro.status_vinculo
        )
        requisicoes_animal = por_id.get(animal_id, []) if animal_id else []
        valores_demograficos = {
            campo: _valor_demografico(requisicoes_animal, campo)
            for campo in DEMOGRAFIA
        }
        demografia = {campo: valor for campo, (valor, _) in valores_demograficos.items()}
        animais.append([
            animal_id, provisoria, status,
            demografia["especie"], demografia["raca"], demografia["idade"],
            demografia["peso"], demografia["sexo"],
            sum(d.modalidade == "ECO" for d in registros),
            sum(d.modalidade == "ECG" for d in registros),
            sum(d.modalidade == "REQUISICAO" for d in registros),
        ])
        for campo, (valor, status) in valores_demograficos.items():
            if status == AMBIGUO:
                pendencias.append([
                    None, animal_id, provisoria, "CADASTRO", campo,
                    status, None, "valores divergentes nas requisições",
                ])

    for documento in todos:
        animal_id = documento.animal_id
        provisoria = None if animal_id else documento.identificacao_provisoria
        data_campo = documento.campos.get("data") or documento.campos.get("data_exame")
        data = data_campo.raw if data_campo and data_campo.status == OK else None
        exames.append([
            documento.ref, animal_id, provisoria, documento.status_vinculo,
            documento.modalidade, data,
        ])

        layout = carregar_layout_por_tipo(documento.modalidade.lower())
        for nome, campo in documento.campos.items():
            spec = layout["campos"][nome]
            if nome in sensiveis or spec.get("persistir_pesquisa") is False:
                continue
            bruto = campo.raw
            if nome in textuais and bruto:
                bruto = "[texto livre omitido]"
            campos_ws.append([
                documento.ref, animal_id, provisoria, documento.modalidade,
                nome, bruto, campo.unidade_raw, campo.status,
                campo.pagina, campo.motivo,
            ])
            if campo.status != OK:
                pendencias.append([
                    documento.ref, animal_id, provisoria, documento.modalidade,
                    nome, campo.status, campo.pagina, campo.motivo,
                ])
                pendencias.cell(pendencias.max_row, 6).fill = (
                    COR_STATUS.get(campo.status, COR_STATUS["nao_encontrado"]))
        if not animal_id:
            pendencias.append([
                documento.ref, None, provisoria, documento.modalidade,
                "animal_id", documento.status_vinculo, None,
                "vínculo por código ainda não disponível",
            ])

    for planilha in livro.worksheets:
        _aplicar_estilo(planilha)
    for planilha, nome in (
        (animais, "AnimaisTabela"),
        (exames, "DocumentosTabela"),
        (campos_ws, "CamposTabela"),
        (pendencias, "PendenciasTabela"),
    ):
        _adicionar_tabela(planilha, nome)

    descritor, temporario = tempfile.mkstemp(
        prefix=f".{saida.stem}_", suffix=".tmp.xlsx", dir=saida.parent)
    os.close(descritor)
    try:
        livro.save(temporario)
        if saida.exists() and substituir:
            os.replace(temporario, saida)
        else:
            os.rename(temporario, saida)
    finally:
        if os.path.exists(temporario):
            os.unlink(temporario)

    identificacoes_provisorias = sum(
        chave_grupo[0] == "par" for chave_grupo in grupos)
    vinculos_pendentes = sum(
        any(d.status_vinculo == "pendente_vinculo" for d in registros)
        for registros in grupos.values()
    )
    conflitos = sum(
        any(d.status_vinculo == "conflito_de_vinculo" for d in registros)
        for registros in grupos.values()
    )
    return {
        "documentos": len(todos),
        "exames": len(documentos),
        "requisicoes": len(requisicoes),
        "animais_com_id": sum(chave_grupo[0] == "id" for chave_grupo in grupos),
        "identificacoes_provisorias": identificacoes_provisorias,
        "vinculos_pendentes": vinculos_pendentes,
        "conflitos": conflitos,
        "falhas": 0,
    }


def exportar_tabela(eco_dir: Path, ecg_dir: Path, requisicao_dir: Path,
                    saida: Path, chave_db: Path | None = None,
                    substituir: bool = False) -> dict[str, int]:
    raiz = RAIZ.resolve()
    saida = Path(saida).resolve()
    chave_db = Path(chave_db or saida.parent / "chave_ligacao.db").resolve()
    if saida.is_relative_to(raiz) or chave_db.is_relative_to(raiz):
        raise ValueError("saída e chave devem ficar fora do repositório")
    if saida.exists() and not substituir:
        raise ValueError("arquivo de saída já existe; use --substituir para atualizar")
    saida.parent.mkdir(parents=True, exist_ok=True)

    eco, duplicados_eco = _ler_pasta(Path(eco_dir), "eco")
    ecg, duplicados_ecg = _ler_pasta(Path(ecg_dir), "ecg")
    requisicoes, duplicados_req = _ler_pasta(Path(requisicao_dir), "requisicao")
    chave = animal_key.conectar(chave_db)
    try:
        _vincular_requisicoes(requisicoes, eco + ecg, chave)
        resumo = _gerar_livro(
            eco + ecg, requisicoes, saida, substituir)
    finally:
        chave.close()
    resumo["duplicados"] = duplicados_eco + duplicados_ecg + duplicados_req
    return resumo


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--eco", required=True, type=Path)
    parser.add_argument("--ecg", required=True, type=Path)
    parser.add_argument("--requisicoes", required=True, type=Path)
    parser.add_argument("--saida", required=True, type=Path)
    parser.add_argument("--chave-db", type=Path)
    parser.add_argument("--substituir", action="store_true")
    args = parser.parse_args()
    try:
        resumo = exportar_tabela(
            args.eco, args.ecg, args.requisicoes, args.saida,
            args.chave_db, args.substituir)
    except Exception:
        print("Erro: não foi possível gerar a tabela preliminar.", file=sys.stderr)
        return 1
    print(
        "Tabela criada; "
        + "; ".join(f"{chave}: {valor}" for chave, valor in sorted(resumo.items()))
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
