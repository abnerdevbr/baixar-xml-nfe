from __future__ import annotations

import re
from pathlib import Path

PASTA_FORMATO = "NFE XML - {tipo} - {empresa}"
LIMITE_CAMINHO = 200


def sanitizar_empresa(empresa: str) -> str:
    nome = re.sub(r'[\\/:*?"<>|]', "", empresa)
    nome = re.sub(r"\s+", " ", nome).strip().rstrip(". ")
    if not nome:
        raise ValueError("Informe um nome de empresa válido para criar a pasta de destino.")
    return nome


def pasta_destino(desktop: str | Path, tipo: str, empresa: str) -> Path:
    if tipo not in {"ENTRADA", "SAIDA"}:
        raise ValueError("O tipo de nota deve ser ENTRADA ou SAIDA.")
    base = Path(desktop)
    nome_empresa = sanitizar_empresa(empresa)
    prefixo = PASTA_FORMATO.format(tipo=tipo, empresa="")
    max_empresa = max(1, LIMITE_CAMINHO - len(str(base)) - len(prefixo) - 1)
    return base / PASTA_FORMATO.format(tipo=tipo, empresa=nome_empresa[:max_empresa].rstrip(". "))
