"""Ejecuta `export_demo` SIN red: cualquier intento de HTTP o de conexión por socket lanza error.

Sirve para regenerar una demo usando solo la caché local (data/cache/openf1/). Mismos argumentos
que `backend.tools.export_demo`. Ejemplo (desde la raíz del repo):

    .venv/Scripts/python.exe -m backend.tools.export_demo_offline --year 2024 --country Canada --out <tmp>/2024-canada.json

Ojo: `export_demo` escribe además un `index.json` junto a la salida; usa un directorio temporal.
"""
from __future__ import annotations

import socket
import sys

import httpx


def _bloqueado(*_a, **_k):
    raise RuntimeError("RED BLOQUEADA: intento de conexión durante la exportación offline")


def bloquear_red() -> None:
    httpx.Client.get = _bloqueado
    httpx.Client.request = _bloqueado
    httpx.Client.send = _bloqueado
    socket.socket.connect = _bloqueado


def main(argv=None) -> int:
    bloquear_red()
    from .export_demo import main as export_main
    return export_main(argv if argv is not None else sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
