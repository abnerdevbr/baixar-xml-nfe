import requests

from app.core.api_client import interpretar_resposta
from app.core.errors import ApiError


def response(status: int, payload: dict | bytes, headers: dict | None = None) -> requests.Response:
    result = requests.Response()
    result.status_code = status
    result.headers.update(headers or {})
    if isinstance(payload, dict):
        result._content = __import__("json").dumps(payload).encode()
        result.headers["Content-Type"] = "application/json"
    else:
        result._content = payload
    return result


def test_resposta_xml_preserva_bytes() -> None:
    xml = b"\xef\xbb\xbf  <nfeProc><NFe/></nfeProc>"
    assert interpretar_resposta(response(200, xml)) == xml


def test_resposta_xml_com_bom_utf16_preserva_bytes() -> None:
    xml = "  <nfeProc><NFe/></nfeProc>".encode("utf-16")
    assert interpretar_resposta(response(200, xml)) == xml


def test_erro_429_le_codigo_e_retry_after() -> None:
    result = response(429, {"error": "limite_minuto", "message": "aguarde"}, {"Retry-After": "12"})
    try:
        interpretar_resposta(result)
    except ApiError as exc:
        assert exc.code == "limite_minuto"
        assert exc.retry_after == 12
    else:
        raise AssertionError("A resposta 429 deveria produzir ApiError.")


def test_xml_inesperado_nao_e_aceito() -> None:
    try:
        interpretar_resposta(response(200, b"not xml"))
    except ApiError as exc:
        assert exc.code == "resposta_inesperada"
    else:
        raise AssertionError("Conteúdo não XML foi aceito.")


def test_429_sem_codigo_reconhecido_vira_limite_minuto() -> None:
    try:
        interpretar_resposta(response(429, {"message": "limite"}, {"Retry-After": "2"}))
    except ApiError as exc:
        assert exc.code == "limite_minuto"
        assert exc.retry_after == 2
    else:
        raise AssertionError("Resposta 429 deveria ser repetida como limite por minuto.")


def test_401_sem_codigo_interrompe_por_chave_api_invalida() -> None:
    try:
        interpretar_resposta(response(401, {"message": "unauthorized"}))
    except ApiError as exc:
        assert exc.code == "chave_api_invalida"
        assert exc.fatal
    else:
        raise AssertionError("Resposta 401 deveria interromper a execução.")
