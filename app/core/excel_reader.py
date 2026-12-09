from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

from openpyxl import load_workbook
from openpyxl.utils import column_index_from_string

from app.core.chave import normalizar_chave, validar_chave, fora_da_janela

NUMERO_CORROMPIDO = (
    "A célula está formatada como número e a chave foi corrompida pelo Excel. "
    "Formate a coluna como Texto e cole as chaves de novo."
)


@dataclass(frozen=True)
class RegistroChave:
    linha: int
    chave: str
    status: str
    codigo_erro: str = ""
    mensagem: str = ""

    @property
    def valida(self) -> bool:
        return self.status == "valida"


def indice_coluna(coluna: str) -> int:
    normalizada = coluna.strip().upper()
    if not re.fullmatch(r"[A-Z]{1,3}", normalizada):
        raise ValueError("Informe uma coluna válida, como M ou AC.")
    try:
        indice = column_index_from_string(normalizada)
    except ValueError as exc:
        raise ValueError("A coluna informada é inválida. Use uma coluna entre A e XFD.") from exc
    if indice > 16384:
        raise ValueError("A coluna informada é inválida. Use uma coluna entre A e XFD.")
    return indice


def ler_chaves(
    caminho: str | Path,
    aba: str,
    coluna: str,
    tem_cabecalho: bool,
    pular_fora_janela: bool = False,
) -> list[RegistroChave]:
    path = Path(caminho)
    if path.suffix.lower() == ".xls":
        try:
            import xlrd
        except ImportError as exc:
            raise ValueError("Arquivos .xls antigos exigem xlrd. Salve a planilha como .xlsx.") from exc
        return _ler_xls(path, aba, coluna, tem_cabecalho, pular_fora_janela, xlrd)

    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        if aba not in workbook.sheetnames:
            raise ValueError(f"A aba '{aba}' não existe na planilha.")
        sheet = workbook[aba]
        col_index = indice_coluna(coluna)
        inicio = 2 if tem_cabecalho else 1
        vistos: set[str] = set()
        registros: list[RegistroChave] = []
        for linha, (valor,) in enumerate(
            sheet.iter_rows(min_row=inicio, min_col=col_index, max_col=col_index, values_only=True),
            start=inicio,
        ):
            registro = _criar_registro(linha, valor, vistos, pular_fora_janela)
            if registro is not None:
                registros.append(registro)
        return registros
    finally:
        workbook.close()


def _criar_registro(
    linha: int, valor: object, vistos: set[str], pular_fora_janela: bool
) -> RegistroChave | None:
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        return RegistroChave(linha, str(valor), "invalida", "celula_numerica", NUMERO_CORROMPIDO)
    chave = normalizar_chave(valor)
    if chave in vistos:
        return RegistroChave(linha, chave, "duplicada", "duplicada", "Chave duplicada na planilha.")
    vistos.add(chave)
    codigo = validar_chave(chave)
    if codigo:
        mensagens = {
            "chave_invalida": "A chave deve conter exatamente 44 dígitos.",
            "dv_invalido": "Dígito verificador não confere: confira se algum número foi copiado errado.",
            "tipo_nao_suportado": "Esta chave não é de NF-e modelo 55.",
        }
        return RegistroChave(linha, chave, "invalida", codigo, mensagens[codigo])
    if pular_fora_janela and fora_da_janela(chave):
        return RegistroChave(
            linha,
            chave,
            "pulada",
            "data_fora_da_janela",
            "Nota emitida há mais de 3 meses: use o XML.",
        )
    return RegistroChave(linha, chave, "valida")


def _ler_xls(path: Path, aba: str, coluna: str, tem_cabecalho: bool, pular: bool, xlrd: object) -> list[RegistroChave]:
    workbook = xlrd.open_workbook(str(path), on_demand=True)
    try:
        if aba not in workbook.sheet_names():
            raise ValueError(f"A aba '{aba}' não existe na planilha.")
        sheet = workbook.sheet_by_name(aba)
        col_index = indice_coluna(coluna) - 1
        inicio = 1 if tem_cabecalho else 0
        vistos: set[str] = set()
        registros: list[RegistroChave] = []
        for row_index in range(inicio, sheet.nrows):
            existe_coluna = col_index < sheet.ncols
            valor = sheet.cell_value(row_index, col_index) if existe_coluna else ""
            if existe_coluna and sheet.cell_type(row_index, col_index) == xlrd.XL_CELL_NUMBER:
                registro = RegistroChave(row_index + 1, str(valor), "invalida", "celula_numerica", NUMERO_CORROMPIDO)
            else:
                registro = _criar_registro(row_index + 1, valor, vistos, pular)
            if registro is not None:
                registros.append(registro)
        return registros
    finally:
        workbook.release_resources()
