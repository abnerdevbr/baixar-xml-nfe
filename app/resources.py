from __future__ import annotations

from pathlib import Path
import sys


def resource_path(nome: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / nome
