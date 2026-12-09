from datetime import date

import pytest

from app.core.chave import dv_chave, extrair_cnpj, fora_da_janela, validar_chave


def criar_chave(aamm: str = "2601", modelo: str = "55") -> str:
    parcial = f"35{aamm}11222333000181{modelo}001000000001112345678"
    return parcial + str(dv_chave(parcial))


def test_validar_chave_e_extrair_cnpj() -> None:
    chave = criar_chave()
    assert len(chave) == 44
    assert validar_chave(chave) is None
    assert extrair_cnpj(chave) == "11222333000181"


def test_validar_chave_detecta_dv_e_modelo() -> None:
    chave = criar_chave()
    assert validar_chave(chave[:-1] + str((int(chave[-1]) + 1) % 10)) == "dv_invalido"
    assert validar_chave(criar_chave(modelo="65")) == "tipo_nao_suportado"


def test_janela_de_tres_meses() -> None:
    assert not fora_da_janela(criar_chave("2602"), date(2026, 5, 1))
    assert fora_da_janela(criar_chave("2512"), date(2026, 5, 1))
    assert not fora_da_janela(criar_chave("2612"), date(2026, 5, 1))


def test_dv_rejeita_chave_parcial_invalida() -> None:
    with pytest.raises(ValueError):
        dv_chave("123")
