from openpyxl import Workbook

from app.core.chave import dv_chave
from app.core.excel_reader import ler_chaves, indice_coluna


def chave_valida() -> str:
    parcial = "3526011122233300018155001000000001112345678"
    return parcial + str(dv_chave(parcial))


def test_ler_chaves_mantem_linhas_e_detecta_duplicadas_e_numero(tmp_path) -> None:
    caminho = tmp_path / "notas.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Notas"
    sheet["M1"] = "Chave"
    sheet["M2"] = chave_valida()
    sheet["M3"] = chave_valida()
    sheet["M4"] = 123456789012345
    sheet["M5"] = "texto qualquer"
    workbook.save(caminho)

    registros = ler_chaves(caminho, "Notas", "m", True)

    assert [(item.linha, item.status) for item in registros] == [
        (2, "valida"),
        (3, "duplicada"),
        (4, "invalida"),
        (5, "invalida"),
    ]
    assert registros[2].codigo_erro == "celula_numerica"


def test_coluna_invalida() -> None:
    for coluna in ("", "1", "ZZZZ"):
        try:
            indice_coluna(coluna)
        except ValueError:
            continue
        raise AssertionError(f"Coluna aceita incorretamente: {coluna}")


def test_sem_cabecalho_inicia_na_primeira_linha(tmp_path) -> None:
    caminho = tmp_path / "sem_cabecalho.xlsx"
    workbook = Workbook()
    workbook.active["AC1"] = chave_valida()
    workbook.save(caminho)

    registros = ler_chaves(caminho, "Sheet", "AC", False)
    assert registros[0].linha == 1
    assert registros[0].status == "valida"
