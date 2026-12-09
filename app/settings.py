from __future__ import annotations

from PySide6.QtCore import QSettings


class AppSettings:
    def __init__(self) -> None:
        self._settings = QSettings("BaixarNotaXML", "BaixarNotaXML")

    def load(self) -> dict[str, object]:
        remember = self._settings.value("remember_api_key", False, type=bool)
        return {
            "company": self._settings.value("company", "", type=str),
            "api_key": self._settings.value("api_key", "", type=str) if remember else "",
            "remember_api_key": remember,
            "delay": self._settings.value("delay", 1.5, type=float),
        }

    def save(self, company: str, api_key: str, remember: bool, delay: float) -> None:
        self._settings.setValue("company", company)
        self._settings.setValue("remember_api_key", remember)
        self._settings.setValue("api_key", api_key if remember else "")
        self._settings.setValue("delay", delay)
