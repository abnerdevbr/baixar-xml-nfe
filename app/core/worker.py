from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime
import os
from pathlib import Path
import time
import threading

import requests
from PySide6.QtCore import QObject, Signal, Slot

from app.core.api_client import consultar, interpretar_resposta
from app.core.errors import ApiError, mensagem_erro
from app.core.excel_reader import RegistroChave
from app.core.chave import extrair_cnpj


@dataclass(frozen=True)
class Resultado:
    linha: int
    chave: str
    status: str
    codigo_erro: str = ""
    mensagem: str = ""


class DownloadWorker(QObject):
    log = Signal(object)
    progresso = Signal(int, int)
    status = Signal(str)
    concluido = Signal(object, str, str)
    falha = Signal(str)

    def __init__(
        self,
        registros: list[RegistroChave],
        destino: Path,
        pausa: float,
        api_key: str,
        certificados_windows: bool,
    ) -> None:
        super().__init__()
        self.registros = registros
        self.destino = destino
        self.pausa = pausa
        self.api_key = api_key
        self.certificados_windows = certificados_windows
        self._cancelar = threading.Event()

    def cancelar(self) -> None:
        self._cancelar.set()

    @Slot()
    def executar(self) -> None:
        resultados: list[Resultado] = []
        interrompido = False
        session: requests.Session | None = None
        try:
            self.destino.mkdir(parents=True, exist_ok=True)
            session = requests.Session()
            verify: bool | str = True
            if self.certificados_windows:
                try:
                    import truststore
                except ImportError as exc:
                    raise RuntimeError("O pacote truststore não está instalado.") from exc
                truststore.inject_into_ssl()
            bloqueados: set[str] = set()
            pausa_extra_ate = 0.0
            total = len(self.registros)
            for indice, registro in enumerate(self.registros, start=1):
                if self._cancelar.is_set():
                    interrompido = True
                    break
                resultado, fatal, pausa_extra_ate = self._processar(
                    session, registro, bloqueados, verify, pausa_extra_ate
                )
                resultados.append(resultado)
                self.log.emit(resultado)
                self.progresso.emit(indice, total)
                if fatal:
                    interrompido = True
                    break
            if len(resultados) < total:
                for indice in range(len(resultados), total):
                    registro = self.registros[indice]
                    motivo = "Download cancelado pelo usuário." if self._cancelar.is_set() else "Execução interrompida por erro fatal."
                    resultado = Resultado(registro.linha, registro.chave, "pulada", "execucao_interrompida", motivo)
                    resultados.append(resultado)
                    self.log.emit(resultado)
                    self.progresso.emit(indice + 1, total)
            relatorio = self._salvar_relatorio(resultados)
            motivo = "cancelado" if self._cancelar.is_set() else "interrompido" if interrompido else "concluido"
            self.concluido.emit(resultados, str(relatorio), motivo)
        except Exception as exc:
            self.falha.emit(str(exc))
        finally:
            if session is not None:
                session.close()

    def _processar(
        self,
        session: requests.Session,
        registro: RegistroChave,
        bloqueados: set[str],
        verify: bool | str,
        pausa_extra_ate: float,
    ) -> tuple[Resultado, bool, float]:
        if not registro.valida:
            return (
                Resultado(registro.linha, registro.chave, registro.status, registro.codigo_erro, registro.mensagem),
                False,
                pausa_extra_ate,
            )

        arquivo = self.destino / f"{registro.chave}.xml"
        if arquivo.is_file() and arquivo.stat().st_size > 0:
            return Resultado(registro.linha, registro.chave, "ja_existia", "", "Arquivo já existe."), False, pausa_extra_ate
        cnpj = extrair_cnpj(registro.chave)
        if cnpj in bloqueados:
            return Resultado(registro.linha, registro.chave, "pulada", "cota_cnpj", mensagem_erro("cota_cnpj")), False, pausa_extra_ate

        tentativas_servico = 0
        while not self._cancelar.is_set():
            try:
                response = consultar(session, registro.chave, self.api_key or None, verify)
                pausa_extra_ate = self._atualizar_limite(response, pausa_extra_ate)
                conteudo = interpretar_resposta(response)
                if self._cancelar.is_set():
                    return Resultado(registro.linha, registro.chave, "pulada", "cancelada", "Download cancelado."), False, pausa_extra_ate
                temporario = self.destino / f"{registro.chave}.xml.part"
                try:
                    temporario.write_bytes(conteudo)
                    os.replace(temporario, arquivo)
                finally:
                    if temporario.exists():
                        temporario.unlink()
                self._aguardar_pausa(pausa_extra_ate)
                return Resultado(registro.linha, registro.chave, "baixada", "", "XML baixado com sucesso."), False, pausa_extra_ate
            except requests.exceptions.SSLError:
                return (
                    Resultado(
                        registro.linha,
                        registro.chave,
                        "erro",
                        "ssl_error",
                        "Não foi possível validar o certificado do site. Pode ser antivírus ou proxy interceptando HTTPS. Tente marcar 'Usar certificados do Windows'.",
                    ),
                    True,
                    pausa_extra_ate,
                )
            except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as exc:
                if tentativas_servico >= 3:
                    resultado = Resultado(registro.linha, registro.chave, "erro", "servico_indisponivel", f"{mensagem_erro('servico_indisponivel')}: {exc}")
                    return resultado, False, pausa_extra_ate
                espera = (5, 15, 45)[tentativas_servico]
                tentativas_servico += 1
                self._aguardar(espera, "Falha de rede; nova tentativa")
            except ApiError as exc:
                if exc.code == "limite_minuto":
                    espera = max(1.0, exc.retry_after) + 1.0
                    self._aguardar(espera, "Limite por minuto atingido")
                    continue
                if exc.code == "cota_cnpj":
                    bloqueados.add(cnpj)
                    self._aguardar_pausa(pausa_extra_ate)
                    return Resultado(registro.linha, registro.chave, "pulada", exc.code, exc.message), False, pausa_extra_ate
                if exc.code == "servico_indisponivel":
                    if tentativas_servico >= 3:
                        self._aguardar_pausa(pausa_extra_ate)
                        return Resultado(registro.linha, registro.chave, "erro", exc.code, exc.message), False, pausa_extra_ate
                    espera = (5, 15, 45)[tentativas_servico]
                    tentativas_servico += 1
                    self._aguardar(espera, "Serviço indisponível; nova tentativa")
                    continue
                self._aguardar_pausa(pausa_extra_ate)
                return Resultado(registro.linha, registro.chave, "erro", exc.code, exc.message), exc.fatal, pausa_extra_ate

        return Resultado(registro.linha, registro.chave, "pulada", "cancelada", "Download cancelado."), False, pausa_extra_ate

    def _aguardar_pausa(self, pausa_extra_ate: float) -> None:
        pausa = max(self.pausa, pausa_extra_ate - time.time())
        self._aguardar(pausa, "Pausa entre consultas")

    def _atualizar_limite(self, response: requests.Response, pausa_extra_ate: float) -> float:
        try:
            restantes = int(response.headers.get("X-RateLimit-Remaining", ""))
            reset = float(response.headers.get("X-RateLimit-Reset", "0"))
        except ValueError:
            return pausa_extra_ate
        if restantes <= 3 and reset > time.time():
            self.status.emit(f"Limite próximo: pausa ampliada até {datetime.fromtimestamp(reset):%H:%M:%S}.")
            return max(pausa_extra_ate, reset)
        return pausa_extra_ate

    def _aguardar(self, segundos: float, motivo: str) -> None:
        fim = time.monotonic() + max(0.0, segundos)
        proxima_atualizacao = 0
        while not self._cancelar.is_set():
            restante = fim - time.monotonic()
            if restante <= 0:
                return
            atual = int(restante + 0.999)
            if atual != proxima_atualizacao:
                self.status.emit(f"{motivo}: aguardando {atual} s.")
                proxima_atualizacao = atual
            self._cancelar.wait(min(0.1, restante))

    def _salvar_relatorio(self, resultados: list[Resultado]) -> Path:
        nome = datetime.now().strftime("relatorio_%Y%m%d_%H%M%S.csv")
        destino = self.destino / nome
        with destino.open("w", encoding="utf-8-sig", newline="") as arquivo:
            writer = csv.writer(arquivo, delimiter=";")
            writer.writerow(("linha_excel", "chave", "status", "codigo_erro", "mensagem"))
            writer.writerows(
                (item.linha, item.chave, item.status, item.codigo_erro, item.mensagem)
                for item in resultados
            )
        return destino
