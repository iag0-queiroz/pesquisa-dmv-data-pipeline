"""Exporta extrações ECO para uma planilha com o esquema do banco de dados."""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import CONFIG, carregar_layout_por_tipo, carregar_yaml
from src.extraction.extractor import ExtractionError, FieldResult, extrair_pdf
from src.normalization.normalize import normalizar_campo

ABA_ANIMAIS = "Cadastro animais"
ABA_AVALIACOES = "Avaliacoes exames"
ABA_EXTRACAO = "Extracao ECO"
LINHA_CABECALHO_ANIMAIS = 2
LINHA_CABECALHO_AVALIACOES = 4
COLUNAS_AVALIACAO = (
    "ID avaliacao",
    "ID animal",
    "Data avaliacao",
    "ECG realizado",
    "Ritmo ECG",
    "FC bpm",
    "PR ms",
    "QRS ms",
    "QT ms",
    "Onda P duracao ms",
    "Onda Pamplitude mV",
    "Onda Q amplitude mV",
    "Onda R amplitude mV",
    "Onda S amplitude mV",
    "Onda T amplitude mV",
    "Arritmia presente",
    "Tipo arritmia",
    "ECO realizado",
    "AE Ao",
    "AE dimensao",
    "VE dimensao",
    "Funcao ventricular",
    "Alteracao valvar",
    "Regurgitacao mitral",
    "Intensidade regurgitacao",
    "Estagio ACVIM no ECO",
    "RTX realizada",
    "VHS",
    "VLAS",
    "Silhueta cardiaca",
    "Alteracao pulmonar",
    "Congestao pulmonar",
    "Edema pulmonar",
    "ECG classificacao",
    "ECO classificacao",
    "RTX classificacao",
    "Sinais clinicos na data",
    "Observacoes laudo",
)
MAPEAMENTO_DIRETO = {
    "Data avaliacao": "data_exame",
    "AE Ao": "relacao_ae_ao",
    "AE dimensao": "diametro_atrio_esquerdo",
    "Observacoes laudo": "impressao_diagnostica",
}
CABECALHO_EXTRACAO = (
    "ID avaliacao",
    "Campo",
    "Valor extraido",
    "Unidade",
    "Status",
    "Pagina",
    "Motivo",
)
COR_CABECALHO = "1F4E78"


def _hash_arquivo(caminho: Path) -> str:
    digest = hashlib.sha256()
    with caminho.open("rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1 << 20), b""):
            digest.update(bloco)
    return digest.hexdigest()


def _cabecalhos_modelo(caminho: Path) -> tuple[list[str], list[str]]:
    livro = load_workbook(caminho, read_only=True, data_only=True)
    try:
        if ABA_ANIMAIS not in livro.sheetnames or ABA_AVALIACOES not in livro.sheetnames:
            raise ValueError("modelo sem as abas esperadas")
        animais = [
            valor for valor in next(livro[ABA_ANIMAIS].iter_rows(
                min_row=LINHA_CABECALHO_ANIMAIS,
                max_row=LINHA_CABECALHO_ANIMAIS,
                values_only=True,
            ))
        ]
        avaliacoes = [
            valor for valor in next(livro[ABA_AVALIACOES].iter_rows(
                min_row=LINHA_CABECALHO_AVALIACOES,
                max_row=LINHA_CABECALHO_AVALIACOES,
                values_only=True,
            ))
        ]
    finally:
        livro.close()
    return (
        [str(valor) for valor in animais if valor is not None],
        [str(valor) for valor in avaliacoes if valor is not None],
    )


def _valor_direto(campo: FieldResult, spec: dict[str, Any]) -> Any:
    if campo.status != "ok":
        return None
    if spec.get("tipo") == "texto":
        return campo.raw
    normalizado = normalizar_campo(campo, spec)
    return normalizado.valor if normalizado.status == "ok" else None


def _estilizar_cabecalho(planilha: Any, linha: int) -> None:
    for celula in planilha[linha]:
        if celula.value is not None:
            celula.fill = PatternFill("solid", fgColor=COR_CABECALHO)
            celula.font = Font(bold=True, color="FFFFFF")
            celula.alignment = Alignment(wrap_text=True, vertical="center")
    planilha.row_dimensions[linha].height = 32


def _adicionar_tabela(planilha: Any, nome: str, linha_cabecalho: int) -> None:
    if planilha.max_row <= linha_cabecalho:
        return
    fim = planilha.cell(linha_cabecalho, planilha.max_column).column_letter
    tabela = Table(
        displayName=nome,
        ref=f"A{linha_cabecalho}:{fim}{planilha.max_row}",
    )
    tabela.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2",
        showFirstColumn=False,
        showLastColumn=False,
        showRowStripes=True,
        showColumnStripes=False,
    )
    planilha.add_table(tabela)


def _preparar_livro(cabecalhos_animais: list[str],
                    cabecalhos_avaliacoes: list[str]) -> Workbook:
    livro = Workbook()
    animais = livro.active
    animais.title = ABA_ANIMAIS
    animais["A1"] = "Cadastro de animais"
    for coluna, cabecalho in enumerate(cabecalhos_animais, 1):
        animais.cell(LINHA_CABECALHO_ANIMAIS, coluna, cabecalho)
    animais.freeze_panes = "A3"
    _estilizar_cabecalho(animais, LINHA_CABECALHO_ANIMAIS)

    avaliacoes = livro.create_sheet(ABA_AVALIACOES)
    avaliacoes["A1"] = "AVALIACOES E EXAMES"
    avaliacoes["A2"] = (
        "Uma linha por ECO. O ID animal fica vazio quando nao ha chave de ligacao."
    )
    for coluna, cabecalho in enumerate(cabecalhos_avaliacoes, 1):
        avaliacoes.cell(LINHA_CABECALHO_AVALIACOES, coluna, cabecalho)
    avaliacoes.freeze_panes = "A5"
    _estilizar_cabecalho(avaliacoes, LINHA_CABECALHO_AVALIACOES)

    extracao = livro.create_sheet(ABA_EXTRACAO)
    extracao.append(list(CABECALHO_EXTRACAO))
    extracao.freeze_panes = "A2"
    _estilizar_cabecalho(extracao, 1)
    return livro


def exportar_eco(entrada: Path, modelo: Path, destino: Path) -> dict[str, int]:
    entrada, modelo, destino = Path(entrada), Path(modelo), Path(destino)
    if not entrada.is_dir():
        raise ValueError("pasta de entrada inválida")
    if not modelo.is_file():
        raise ValueError("planilha modelo não encontrada")
    if destino.resolve() == modelo.resolve():
        raise ValueError("o destino não pode sobrescrever a planilha modelo")
    if destino.exists():
        raise ValueError("o arquivo de destino já existe")

    cabecalhos_animais, cabecalhos_avaliacoes = _cabecalhos_modelo(modelo)
    if tuple(cabecalhos_avaliacoes) != COLUNAS_AVALIACAO:
        raise ValueError("cabeçalhos da planilha modelo diferentes do esquema esperado")
    if "ID animal" not in cabecalhos_animais:
        raise ValueError("cabeçalhos do cadastro animal incompletos")

    caminhos = sorted(
        caminho for caminho in entrada.iterdir()
        if caminho.is_file() and caminho.suffix.lower() == ".pdf"
    )
    if not caminhos:
        raise ValueError("pasta sem PDFs")

    layout = carregar_layout_por_tipo("eco")
    campos_sensiveis = set(
        carregar_yaml(CONFIG / "campos_sensiveis.yaml").get("campos", [])
    )
    ids_vistos: set[str] = set()
    documentos: list[tuple[str, dict[str, FieldResult]]] = []
    duplicados = 0
    falhas: list[tuple[int, str]] = []
    for indice, caminho in enumerate(caminhos, 1):
        try:
            hash_ = _hash_arquivo(caminho)
            id_avaliacao = f"ECO-{hash_[:12]}"
            if hash_ in ids_vistos:
                duplicados += 1
                continue
            resultados = extrair_pdf(caminho)
            if set(resultados) != set(layout["campos"]):
                raise ValueError("tipo de documento diferente de ECO")
            ids_vistos.add(hash_)
            documentos.append((id_avaliacao, resultados))
        except (ExtractionError, OSError, ValueError) as erro:
            falhas.append((indice, type(erro).__name__))
    if falhas:
        detalhes = ", ".join(f"PDF #{indice}: {tipo}" for indice, tipo in falhas)
        raise ValueError(
            f"{len(falhas)} PDF(s) falharam ({detalhes}); "
            "nenhum arquivo de saída foi criado"
        )
    if len({identificador for identificador, _ in documentos}) != len(documentos):
        raise ValueError("colisão no identificador derivado do hash")

    indices = {nome: indice + 1 for indice, nome in enumerate(cabecalhos_avaliacoes)}
    livro = _preparar_livro(cabecalhos_animais, cabecalhos_avaliacoes)
    planilha = livro[ABA_AVALIACOES]
    extracao = livro[ABA_EXTRACAO]
    for id_avaliacao, resultados in documentos:
        linha = [None] * len(cabecalhos_avaliacoes)
        linha[indices["ID avaliacao"] - 1] = id_avaliacao
        linha[indices["ECO realizado"] - 1] = "Sim"
        for cabecalho, nome_campo in MAPEAMENTO_DIRETO.items():
            campo = resultados.get(nome_campo)
            spec = layout["campos"].get(nome_campo)
            if campo is not None and spec is not None:
                linha[indices[cabecalho] - 1] = _valor_direto(campo, spec)
        planilha.append(linha)

        for nome, campo in resultados.items():
            valor = None if nome in campos_sensiveis else campo.raw
            unidade = None if nome in campos_sensiveis else campo.unidade_raw
            extracao.append([
                id_avaliacao,
                nome,
                valor,
                unidade,
                campo.status,
                campo.pagina,
                campo.motivo,
            ])

    _adicionar_tabela(planilha, "AvaliacoesECO", LINHA_CABECALHO_AVALIACOES)
    for coluna in livro.worksheets:
        coluna.sheet_view.showGridLines = False
        for cells in coluna.columns:
            letra = cells[0].column_letter
            coluna.column_dimensions[letra].width = min(
                40, max(14, max(len(str(cell.value or "")) for cell in cells[:100]) + 2)
            )
    destino.parent.mkdir(parents=True, exist_ok=True)
    livro.save(destino)
    return {
        "documentos": len(documentos),
        "duplicados": duplicados,
        "falhas": len(falhas),
        "campos_por_documento": len(layout["campos"]),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entrada", required=True, type=Path)
    parser.add_argument("--modelo", required=True, type=Path)
    parser.add_argument("--saida", default=Path("saida/eco_setembro.xlsx"), type=Path)
    args = parser.parse_args()
    try:
        resumo = exportar_eco(args.entrada, args.modelo, args.saida)
    except Exception as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    print(
        f"Documentos ECO: {resumo['documentos']}; "
        f"duplicados ignorados: {resumo['duplicados']}; "
        f"falhas: {resumo['falhas']}; planilha criada."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
