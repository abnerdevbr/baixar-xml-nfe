from __future__ import annotations

import codecs
import json
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone

import requests

from app.core.errors import ApiError, CODIGOS_PARA_ENCERRAR, MENSAGENS, mensagem_erro

API_URL = "https://portaldanfe.com/api/v1/consulta"
TIMEOUT = (10, 30)


def consultar(
    session: requests.Session,
    chave: str,
    api_key: str | None = None,
    verify: bool = True,
) -> requests.Response:
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["X-Api-Key"] = api_key
    return session.post(
        API_URL,
        json={"chave": chave, "format": "xml"},
        headers=headers,
        timeout=TIMEOUT,
        verify=verify,
    )


def interpretar_resposta(response: requests.Response) -> bytes:
    if response.status_code == 200:
        conteudo = response.content
        try:
            if conteudo.startswith(codecs.BOM_UTF32_BE) or conteudo.startswith(codecs.BOM_UTF32_LE):
                texto = conteudo.decode("utf-32")
            elif conteudo.startswith(codecs.BOM_UTF16_BE) or conteudo.startswith(codecs.BOM_UTF16_LE):
                texto = conteudo.decode("utf-16")
            else:
                texto = conteudo.decode("utf-8-sig")
        except UnicodeDecodeError:
            texto = ""
        inspecao = texto.lstrip()
        if inspecao.startswith("<") and ("<NFe" in inspecao or "<nfeProc" in inspecao):
            return conteudo
        raise ApiError("resposta_inesperada", mensagem_erro("resposta_inesperada"), 200)

    payload: dict[str, object] = {}
    try:
        decoded = response.json()
        if isinstance(decoded, dict):
            payload = decoded
    except (ValueError, json.JSONDecodeError):
        pass

    raw_code = response.headers.get("X-Error-Code") or payload.get("error")
    code = raw_code if isinstance(raw_code, str) else ""
    if response.status_code == 429 and code not in MENSAGENS:
        code = "limite_minuto"
    elif response.status_code == 401 and code not in MENSAGENS:
        code = "chave_api_invalida"
    elif response.status_code >= 500 and code not in MENSAGENS:
        code = "servico_indisponivel"
    if not code:
        code = {429: "limite_minuto", 500: "servico_indisponivel", 502: "servico_indisponivel",
                503: "servico_indisponivel", 504: "servico_indisponivel"}.get(
                    response.status_code, f"http_{response.status_code}"
                )
    raw_detail = payload.get("message", "")
    detail = raw_detail if isinstance(raw_detail, str) else ""
    message = mensagem_erro(code, detail)
    retry_after = _retry_after(response.headers.get("Retry-After"))
    retryable = code in {"limite_minuto", "servico_indisponivel"}
    fatal = code in CODIGOS_PARA_ENCERRAR or response.status_code == 403
    raise ApiError(code, message, response.status_code, retry_after, retryable, fatal)


def _retry_after(value: str | None) -> float:
    if not value:
        return 0.0
    try:
        return max(0.0, float(value))
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=timezone.utc)
            return max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            return 0.0
