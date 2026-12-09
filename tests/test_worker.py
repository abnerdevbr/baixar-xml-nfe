import csv
import json
import threading
import time

import requests

from app.core.chave import dv_chave
from app.core.excel_reader import RegistroChave
from app.core.worker import DownloadWorker


def chave_valida() -> str:
    parcial = "3526011122233300018155001000000001112345678"
    return parcial + str(dv_chave(parcial))


def resposta_xml() -> requests.Response:
    response = requests.Response()
    response.status_code = 200
    response._content = b"<nfeProc><NFe/></nfeProc>"
    return response


def test_worker_baixa_xml_atomicamente_e_gera_relatorio(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("app.core.worker.consultar", lambda *_: resposta_xml())
    registro = RegistroChave(7, chave_valida(), "valida")
    worker = DownloadWorker([registro], tmp_path, 1.1, "", False)
    monkeypatch.setattr(worker, "_aguardar", lambda *_: None)
    sinais = []
    worker.concluido.connect(lambda resultados, relatorio, motivo: sinais.append((resultados, relatorio, motivo)))

    worker.executar()

    assert (tmp_path / f"{registro.chave}.xml").read_bytes() == b"<nfeProc><NFe/></nfeProc>"
    resultado, relatorio, motivo = sinais[0]
    assert resultado[0].status == "baixada"
    assert motivo == "concluido"
    with open(relatorio, encoding="utf-8-sig", newline="") as arquivo:
        linhas = list(csv.reader(arquivo, delimiter=";"))
    assert linhas[0] == ["linha_excel", "chave", "status", "codigo_erro", "mensagem"]
    assert linhas[1][0:3] == ["7", registro.chave, "baixada"]


def test_worker_nao_chama_api_para_arquivo_existente(tmp_path, monkeypatch) -> None:
    registro = RegistroChave(1, chave_valida(), "valida")
    (tmp_path / f"{registro.chave}.xml").write_bytes(b"xml anterior")
    monkeypatch.setattr(
        "app.core.worker.consultar",
        lambda *_: (_ for _ in ()).throw(AssertionError("API não deveria ser chamada")),
    )
    worker = DownloadWorker([registro], tmp_path, 1.1, "", False)
    sinais = []
    worker.concluido.connect(lambda resultados, *_: sinais.append(resultados))

    worker.executar()

    assert sinais[0][0].status == "ja_existia"
    assert (tmp_path / f"{registro.chave}.xml").read_bytes() == b"xml anterior"


def test_cancelar_interrompe_pausa_em_menos_de_dois_segundos(tmp_path) -> None:
    worker = DownloadWorker([], tmp_path, 1.5, "", False)
    thread = threading.Thread(target=worker._aguardar, args=(10, "teste"))
    thread.start()
    time.sleep(0.05)

    inicio = time.monotonic()
    worker.cancelar()
    thread.join(timeout=2)

    assert not thread.is_alive()
    assert time.monotonic() - inicio < 2


def test_worker_repete_mesma_chave_depois_de_429(tmp_path, monkeypatch) -> None:
    chamadas = []
    esperas = []

    def consultar_fake(_session, chave, *_):
        chamadas.append(chave)
        if len(chamadas) == 1:
            response = requests.Response()
            response.status_code = 429
            response.headers["Retry-After"] = "2"
            response._content = json.dumps({"error": "limite_minuto"}).encode()
            return response
        return resposta_xml()

    monkeypatch.setattr("app.core.worker.consultar", consultar_fake)
    registro = RegistroChave(3, chave_valida(), "valida")
    worker = DownloadWorker([registro], tmp_path, 1.1, "", False)
    monkeypatch.setattr(worker, "_aguardar", lambda segundos, _motivo: esperas.append(segundos))
    sinais = []
    worker.concluido.connect(lambda resultados, _relatorio, motivo: sinais.append((resultados, motivo)))

    worker.executar()

    assert chamadas == [registro.chave, registro.chave]
    assert esperas == [3.0, 1.1]
    assert sinais[0][0][0].status == "baixada"
