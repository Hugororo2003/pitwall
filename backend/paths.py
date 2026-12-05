"""Rutas de la aplicación: código/recursos (solo lectura) y datos del usuario (escritura).

En desarrollo los datos viven en <repo>/data. Empaquetada (PyInstaller) los recursos están en
sys._MEIPASS y los datos en un directorio por usuario. PITWALL_DATA_DIR lo sobrescribe todo.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_dir() -> Path:
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parents[1]


def data_dir() -> Path:
    """Directorio de datos del usuario. No lo crea."""
    override = os.environ.get("PITWALL_DATA_DIR")
    if override:
        return Path(override)
    if not is_frozen():
        return Path(__file__).resolve().parents[1] / "data"
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA")
        return (Path(base) if base else Path.home() / "AppData" / "Local") / "pitwall"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "pitwall"
    xdg = os.environ.get("XDG_DATA_HOME")
    return (Path(xdg) if xdg else Path.home() / ".local" / "share") / "pitwall"


def cache_dir() -> Path:
    return data_dir() / "cache"


def recordings_dir() -> Path:
    return data_dir() / "live_recordings"


def logs_dir() -> Path:
    return data_dir() / "logs"


def web_dist() -> Path:
    return resource_dir() / "web" / "dist"
