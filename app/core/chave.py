from __future__ import annotations

import re
from datetime import date


def normalizar_chave(valor: object) -> str:
    return re.sub(r"\D", "", str(valor))


def dv_chave(chave43: str) -> int:
    if len(chave43) != 43 or not chave43.isdigit():
        raise ValueError("A chave parcial deve conter exatamente 43 dígitos.")
    pesos = (2, 3, 4, 5, 6, 7, 8, 9)
    soma = sum(int(digito) * pesos[indice % len(pesos)] for indice, digito in enumerate(reversed(chave43)))
    resto = soma % 11
    return 0 if resto in (0, 1) else 11 - resto


def validar_chave(chave: str) -> str | None:
    if len(chave) != 44 or not chave.isdigit():
        return "chave_invalida"
    if dv_chave(chave[:43]) != int(chave[43]):
        return "dv_invalido"
    if chave[20:22] != "55":
        return "tipo_nao_suportado"
    return None


def extrair_cnpj(chave: str) -> str:
    if len(chave) != 44 or not chave.isdigit():
        raise ValueError("A chave deve conter exatamente 44 dígitos.")
    return chave[6:20]


def fora_da_janela(chave: str, hoje: date | None = None) -> bool:
    if len(chave) != 44 or not chave.isdigit():
        raise ValueError("A chave deve conter exatamente 44 dígitos.")
    hoje = hoje or date.today()
    ano = 2000 + int(chave[2:4])
    mes = int(chave[4:6])
    if not 1 <= mes <= 12:
        return False
    mes_atual = hoje.year * 12 + hoje.month
    mes_emissao = ano * 12 + mes
    return mes_atual - mes_emissao > 3
