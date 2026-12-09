import pytest

from app.core.paths import pasta_destino, sanitizar_empresa


def test_sanitiza_nome_e_monta_pasta(tmp_path) -> None:
    assert sanitizar_empresa("  ACME:   Ltda.  ") == "ACME Ltda"
    assert sanitizar_empresa("A/B") == "AB"
    assert pasta_destino(tmp_path, "ENTRADA", "ACME") == tmp_path / "NFE XML - ENTRADA - ACME"


def test_nome_vazio_e_tipo_invalido() -> None:
    with pytest.raises(ValueError):
        sanitizar_empresa(' /:*?"<>|. ')
    with pytest.raises(ValueError):
        pasta_destino("C:/Desktop", "OUTRO", "Empresa")


def test_caminho_longo_e_truncado(tmp_path) -> None:
    destino = pasta_destino(tmp_path, "SAIDA", "Empresa" * 100)
    assert len(str(destino)) <= 200
