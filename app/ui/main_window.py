from __future__ import annotations

from collections import Counter
from pathlib import Path

from PySide6.QtCore import QRegularExpression, QStandardPaths, QThread, QUrl
from PySide6.QtGui import QCloseEvent, QDesktopServices, QIcon, QRegularExpressionValidator
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from app.core.excel_reader import RegistroChave, indice_coluna, ler_chaves
from app.core.paths import pasta_destino
from app.resources import resource_path
from app.core.worker import DownloadWorker, Resultado
from app.settings import AppSettings


STATUS_LABELS = {
    "baixada": "OK",
    "ja_existia": "Já existia",
    "pulada": "Pulada",
    "erro": "Erro",
    "duplicada": "Duplicada",
    "invalida": "Inválida",
}


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.settings = AppSettings()
        self._thread: QThread | None = None
        self._worker: DownloadWorker | None = None
        self._closing_after_download = False
        self._registros: list[RegistroChave] = []
        self._destino_atual: Path | None = None
        self._carregar_interface()
        self._carregar_settings()
        self._atualizar_estado()

    def _carregar_interface(self) -> None:
        self.setWindowTitle("Baixar XML de NF-e")
        self.setWindowIcon(QIcon(str(resource_path("icon.ico"))))
        self.resize(760, 680)

        central = QWidget(self)
        layout = QVBoxLayout(central)
        dados = QGroupBox("Dados da consulta")
        form = QFormLayout(dados)

        self.arquivo_input = QLineEdit()
        self.arquivo_input.setReadOnly(True)
        self.procurar_button = QPushButton("Procurar...")
        self.procurar_button.clicked.connect(self._procurar_arquivo)
        arquivo_row = QHBoxLayout()
        arquivo_row.addWidget(self.arquivo_input, 1)
        arquivo_row.addWidget(self.procurar_button)
        form.addRow("Planilha Excel:", arquivo_row)

        self.aba_combo = QComboBox()
        form.addRow("Aba:", self.aba_combo)

        self.coluna_input = QLineEdit()
        self.coluna_input.setPlaceholderText("Ex.: M ou AC")
        self.coluna_input.setMaxLength(3)
        self.coluna_input.setValidator(
            QRegularExpressionValidator(QRegularExpression("[A-Za-z]{0,3}"), self.coluna_input)
        )
        self.coluna_input.textChanged.connect(self._normalizar_coluna)
        form.addRow("Coluna da chave:", self.coluna_input)

        self.cabecalho_check = QCheckBox("A primeira linha é cabeçalho")
        self.cabecalho_check.setChecked(True)
        form.addRow("", self.cabecalho_check)

        self.empresa_input = QLineEdit()
        self.empresa_input.setPlaceholderText("Nome da empresa")
        self.empresa_input.textChanged.connect(self._salvar_settings)
        self.empresa_input.textChanged.connect(self._atualizar_destino)
        form.addRow("Nome da empresa:", self.empresa_input)

        self.tipo_combo = QComboBox()
        self.tipo_combo.addItems(["ENTRADA", "SAIDA"])
        self.tipo_combo.currentTextChanged.connect(self._atualizar_destino)
        form.addRow("Tipo das notas:", self.tipo_combo)

        self.pausa_spin = QDoubleSpinBox()
        self.pausa_spin.setRange(1.1, 10.0)
        self.pausa_spin.setSingleStep(0.1)
        self.pausa_spin.setDecimals(1)
        self.pausa_spin.setSuffix(" s")
        self.pausa_spin.setValue(1.5)
        self.pausa_spin.valueChanged.connect(self._salvar_settings)
        form.addRow("Pausa entre consultas:", self.pausa_spin)

        self.api_input = QLineEdit()
        self.api_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_input.textChanged.connect(self._salvar_settings)
        api_row = QHBoxLayout()
        api_row.addWidget(self.api_input, 1)
        self.lembrar_check = QCheckBox("Lembrar")
        self.lembrar_check.toggled.connect(self._salvar_settings)
        api_row.addWidget(self.lembrar_check)
        form.addRow("Chave de API (opcional):", api_row)

        self.certificados_check = QCheckBox("Usar certificados do Windows")
        form.addRow("", self.certificados_check)
        self.janela_check = QCheckBox("Pular notas com mais de 3 meses")
        form.addRow("", self.janela_check)
        self.janela_check.setToolTip(
            "Desmarcado por padrão: a API pode ter XMLs de notas antigas em seu banco."
        )
        self.destino_label = QLabel("Selecione o tipo e informe o nome da empresa.")
        self.destino_label.setWordWrap(True)
        form.addRow("Pasta de destino:", self.destino_label)
        layout.addWidget(dados)

        botoes = QHBoxLayout()
        self.verificar_button = QPushButton("Verificar planilha")
        self.verificar_button.clicked.connect(self._verificar_planilha)
        botoes.addWidget(self.verificar_button)
        self.iniciar_button = QPushButton("Iniciar download")
        self.iniciar_button.clicked.connect(self._iniciar_download)
        botoes.addWidget(self.iniciar_button)
        self.cancelar_button = QPushButton("Cancelar")
        self.cancelar_button.setEnabled(False)
        self.cancelar_button.clicked.connect(self._cancelar_download)
        botoes.addWidget(self.cancelar_button)
        self.abrir_button = QPushButton("Abrir pasta")
        self.abrir_button.clicked.connect(self._abrir_pasta)
        botoes.addWidget(self.abrir_button)
        layout.addLayout(botoes)

        self.status_label = QLabel("Pronto.")
        layout.addWidget(self.status_label)
        self.progresso_bar = QProgressBar()
        self.progresso_bar.setValue(0)
        layout.addWidget(self.progresso_bar)

        self.tabela = QTableWidget(0, 4)
        self.tabela.setHorizontalHeaderLabels(["Linha Excel", "Chave", "Resultado", "Detalhe"])
        self.tabela.setAlternatingRowColors(True)
        self.tabela.horizontalHeader().setStretchLastSection(True)
        self.tabela.setColumnWidth(0, 85)
        self.tabela.setColumnWidth(1, 290)
        self.tabela.setColumnWidth(2, 95)
        layout.addWidget(self.tabela, 1)

        self.contadores = QLabel("Baixadas: 0 | Já existiam: 0 | Puladas: 0 | Com erro: 0")
        layout.addWidget(self.contadores)
        rodape = QHBoxLayout()
        rodape.addStretch()
        self.versao_label = QLabel("Versão 1.0.0 by Abner")
        rodape.addWidget(self.versao_label)
        layout.addLayout(rodape)
        self.setCentralWidget(central)

        for widget in (
            self.aba_combo,
            self.coluna_input,
            self.cabecalho_check,
            self.empresa_input,
            self.tipo_combo,
            self.pausa_spin,
            self.api_input,
            self.lembrar_check,
            self.certificados_check,
            self.janela_check,
        ):
            if isinstance(widget, QLineEdit):
                widget.textChanged.connect(self._atualizar_estado)
            elif isinstance(widget, QComboBox):
                widget.currentTextChanged.connect(self._atualizar_estado)
            elif isinstance(widget, QCheckBox):
                widget.toggled.connect(self._atualizar_estado)
            elif isinstance(widget, QDoubleSpinBox):
                widget.valueChanged.connect(self._atualizar_estado)
        self.aba_combo.currentTextChanged.connect(self._atualizar_estado)
        self._atualizar_destino()

    def _carregar_settings(self) -> None:
        state = self.settings.load()
        self.empresa_input.setText(str(state["company"]))
        self.api_input.setText(str(state["api_key"]))
        self.lembrar_check.setChecked(bool(state["remember_api_key"]))
        self.pausa_spin.setValue(float(state["delay"]))

    def _salvar_settings(self, *_: object) -> None:
        if not hasattr(self, "empresa_input"):
            return
        self.settings.save(
            self.empresa_input.text(),
            self.api_input.text(),
            self.lembrar_check.isChecked(),
            self.pausa_spin.value(),
        )

    def _normalizar_coluna(self, valor: str) -> None:
        convertido = valor.upper()
        if valor != convertido:
            posicao = self.coluna_input.cursorPosition()
            self.coluna_input.blockSignals(True)
            self.coluna_input.setText(convertido)
            self.coluna_input.setCursorPosition(posicao)
            self.coluna_input.blockSignals(False)
        self._atualizar_estado()

    def _procurar_arquivo(self) -> None:
        caminho, _ = QFileDialog.getOpenFileName(
            self,
            "Escolher planilha",
            "",
            "Excel (*.xlsx *.xlsm *.xls)",
        )
        if not caminho:
            return
        try:
            abas = self._nomes_abas(caminho)
        except Exception as exc:
            QMessageBox.critical(self, "Erro ao abrir planilha", str(exc))
            return
        self.arquivo_input.setText(caminho)
        self.aba_combo.clear()
        self.aba_combo.addItems(abas)
        self._registros.clear()
        self._atualizar_estado()

    @staticmethod
    def _nomes_abas(caminho: str) -> list[str]:
        if Path(caminho).suffix.lower() == ".xls":
            try:
                import xlrd
            except ImportError as exc:
                raise ValueError("Arquivos .xls antigos exigem xlrd. Salve a planilha como .xlsx.") from exc
            workbook = xlrd.open_workbook(caminho, on_demand=True)
            try:
                return workbook.sheet_names()
            finally:
                workbook.release_resources()
        from openpyxl import load_workbook

        workbook = load_workbook(caminho, read_only=True, data_only=True)
        try:
            return list(workbook.sheetnames)
        finally:
            workbook.close()

    def _ler_planilha(self) -> list[RegistroChave]:
        caminho = self.arquivo_input.text()
        if not caminho:
            raise ValueError("Escolha uma planilha Excel.")
        coluna = self.coluna_input.text().strip()
        indice_coluna(coluna)
        if not self.empresa_input.text().strip():
            raise ValueError("Informe o nome da empresa.")
        return ler_chaves(
            caminho,
            self.aba_combo.currentText(),
            coluna,
            self.cabecalho_check.isChecked(),
            self.janela_check.isChecked(),
        )

    def _verificar_planilha(self) -> None:
        try:
            registros = self._ler_planilha()
        except Exception as exc:
            QMessageBox.critical(self, "Erro na planilha", str(exc))
            return
        self._registros = registros
        totais = Counter(item.status for item in registros)
        texto = (
            f"Linhas com dados: {len(registros)}\n"
            f"Válidas para consulta: {totais['valida']}\n"
            f"Inválidas: {totais['invalida']}\n"
            f"Duplicadas: {totais['duplicada']}\n"
            f"Fora da janela de 3 meses: {sum(item.codigo_erro == 'data_fora_da_janela' for item in registros)}"
        )
        motivos = [f"Linha {r.linha}: {r.codigo_erro} — {r.mensagem}" for r in registros if r.status != "valida"]
        if motivos:
            texto += "\n\nOcorrências:\n" + "\n".join(motivos[:20])
            if len(motivos) > 20:
                texto += f"\n... e mais {len(motivos) - 20}."
        QMessageBox.information(self, "Verificação da planilha", texto)
        self._atualizar_estado()

    def _iniciar_download(self) -> None:
        try:
            registros = self._ler_planilha()
            destino = pasta_destino(
                QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation),
                self.tipo_combo.currentText(),
                self.empresa_input.text(),
            )
        except Exception as exc:
            QMessageBox.critical(self, "Dados inválidos", str(exc))
            return
        if not registros:
            QMessageBox.information(self, "Planilha vazia", "Não foram encontradas chaves na coluna selecionada.")
            return

        self._registros = registros
        self._destino_atual = destino
        self.tabela.setRowCount(0)
        self.progresso_bar.setRange(0, len(registros))
        self.progresso_bar.setValue(0)
        self._atualizar_contadores([])
        self._set_campos_habilitados(False)
        self.cancelar_button.setEnabled(True)
        self.status_label.setText("Preparando download...")

        self._thread = QThread(self)
        self._worker = DownloadWorker(
            registros,
            destino,
            self.pausa_spin.value(),
            self.api_input.text().strip(),
            self.certificados_check.isChecked(),
        )
        self._worker.moveToThread(self._thread)
        self.iniciar_button.setEnabled(False)
        self.verificar_button.setEnabled(False)
        self._thread.started.connect(self._worker.executar)
        self._worker.log.connect(self._adicionar_log)
        self._worker.progresso.connect(self._atualizar_progresso)
        self._worker.status.connect(self.status_label.setText)
        self._worker.concluido.connect(self._download_concluido)
        self._worker.falha.connect(self._download_falhou)
        self._worker.concluido.connect(self._thread.quit)
        self._worker.falha.connect(self._thread.quit)
        self._thread.finished.connect(self._thread_finalizada)
        self._thread.finished.connect(self._worker.deleteLater)
        self._thread.start()

    def _cancelar_download(self) -> None:
        if self._worker:
            self._worker.cancelar()
            self.cancelar_button.setEnabled(False)
            self.status_label.setText("Cancelando após a chamada em curso...")

    def _adicionar_log(self, resultado: Resultado) -> None:
        linha = self.tabela.rowCount()
        self.tabela.insertRow(linha)
        valores = (
            str(resultado.linha),
            resultado.chave,
            STATUS_LABELS.get(resultado.status, resultado.status),
            resultado.mensagem,
        )
        for coluna, valor in enumerate(valores):
            self.tabela.setItem(linha, coluna, QTableWidgetItem(valor))
        self.tabela.scrollToBottom()

    def _atualizar_progresso(self, atual: int, total: int) -> None:
        self.progresso_bar.setValue(atual)
        self.status_label.setText(f"Processando {atual} de {total}...")

    def _download_concluido(self, resultados: list[Resultado], relatorio: str, motivo: str) -> None:
        self._atualizar_contadores(resultados)
        status_final = {
            "cancelado": "Download cancelado.",
            "interrompido": "Execução interrompida.",
            "concluido": "Download concluído.",
        }
        self.status_label.setText(status_final[motivo])
        totais = Counter(item.status for item in resultados)
        datas = [r for r in resultados if r.codigo_erro == "data_fora_da_janela"]
        resumo = (
            f"Baixadas: {totais['baixada']}\n"
            f"Já existiam: {totais['ja_existia']}\n"
            f"Puladas: {totais['pulada']}\n"
            f"Com erro: {totais['erro']}\n"
            f"Duplicadas: {totais['duplicada']}\n"
            f"Inválidas: {totais['invalida']}\n\n"
            f"Relatório: {relatorio}"
        )
        if datas:
            resumo += "\n\nNotas fora da janela:\n"
            resumo += "\n".join(f"Linha {item.linha}: {item.chave}" for item in datas[:20])
            resumo += "\nPara estas, baixe o XML por outro meio (portal da SEFAZ ou sistema do emitente)."
        box = QMessageBox(self)
        box.setWindowTitle("Resumo do download")
        box.setText(resumo)
        abrir = None
        if self._destino_atual:
            abrir = box.addButton("Abrir pasta", QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Ok)
        box.exec()
        if abrir is not None and box.clickedButton() is abrir:
            self._abrir_pasta()

    def _download_falhou(self, mensagem: str) -> None:
        self.status_label.setText("O download foi interrompido por um erro.")
        QMessageBox.critical(self, "Falha no download", mensagem)

    def _thread_finalizada(self) -> None:
        thread = self._thread
        self._set_campos_habilitados(True)
        self.cancelar_button.setEnabled(False)
        self._worker = None
        self._thread = None
        if thread:
            thread.deleteLater()
        self._atualizar_estado()
        if self._closing_after_download:
            self.close()

    def _atualizar_contadores(self, resultados: list[Resultado]) -> None:
        totais = Counter(item.status for item in resultados)
        self.contadores.setText(
            f"Baixadas: {totais['baixada']} | Já existiam: {totais['ja_existia']} | "
            f"Puladas: {totais['pulada']} | Com erro: {totais['erro']}"
        )

    def _atualizar_destino(self, *_: object) -> None:
        try:
            caminho = pasta_destino(
                QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation),
                self.tipo_combo.currentText(),
                self.empresa_input.text(),
            )
            self.destino_label.setText(str(caminho))
            self._destino_atual = caminho
        except ValueError:
            self.destino_label.setText("Informe um nome de empresa válido.")
            self._destino_atual = None
        self._atualizar_estado()

    def _abrir_pasta(self) -> None:
        caminho = self._destino_atual
        if caminho:
            try:
                caminho.mkdir(parents=True, exist_ok=True)
                if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(caminho))):
                    raise OSError("O Windows não conseguiu abrir a pasta de destino.")
            except OSError as exc:
                QMessageBox.warning(self, "Não foi possível abrir a pasta", str(exc))

    def _atualizar_estado(self, *_: object) -> None:
        ativo = self._thread is None
        planilha = bool(self.arquivo_input.text()) and bool(self.aba_combo.currentText())
        coluna = bool(self.coluna_input.text().strip())
        empresa = bool(self.empresa_input.text().strip()) and self._destino_atual is not None
        self.iniciar_button.setEnabled(ativo and planilha and coluna and empresa)
        self.verificar_button.setEnabled(ativo and planilha and coluna and empresa)
        self.abrir_button.setEnabled(self._destino_atual is not None)

    def _set_campos_habilitados(self, habilitado: bool) -> None:
        for widget in (
            self.procurar_button,
            self.arquivo_input,
            self.aba_combo,
            self.coluna_input,
            self.cabecalho_check,
            self.empresa_input,
            self.tipo_combo,
            self.pausa_spin,
            self.api_input,
            self.lembrar_check,
            self.certificados_check,
            self.janela_check,
        ):
            widget.setEnabled(habilitado)
        for botao in (self.verificar_button,):
            botao.setEnabled(habilitado)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._thread is not None and self._thread.isRunning():
            resposta = QMessageBox.question(
                self,
                "Download em andamento",
                "Deseja cancelar o download e fechar a janela?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if resposta == QMessageBox.StandardButton.Yes:
                self._closing_after_download = True
                self._cancelar_download()
                event.ignore()
                return
            event.ignore()
            return
        event.accept()
