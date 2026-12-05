"""Arranque del servidor en un hilo (para la app de escritorio) y utilidades de puerto."""
from __future__ import annotations

import asyncio
import contextlib
import socket
import sys
import threading
import warnings
from typing import Any, Callable, Iterator, Optional

import uvicorn

DEFAULT_PORTS = (8000, 8765, 8766, 8767, 8768)

# uvicorn warns that its legacy `websockets` impl will change; harmless here, but it would land in
# the user's console/log on every start.
warnings.filterwarnings("ignore", message=r".*`websockets` implementation is deprecated.*")


def loop_factory() -> Optional[Callable[[], asyncio.AbstractEventLoop]]:
    """SelectorEventLoop en Windows (el Proactor es frágil con resets); None = por defecto."""
    if sys.platform == "win32":
        return asyncio.SelectorEventLoop
    return None


def pick_port(host: str = "127.0.0.1", candidates=DEFAULT_PORTS) -> int:
    """Primer puerto libre de `candidates`; si ninguno, uno asignado por el SO."""
    for port in candidates:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind((host, port))
            return port
        except OSError:
            continue
        finally:
            s.close()
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind((host, 0))
        return s.getsockname()[1]
    finally:
        s.close()


class _Server(uvicorn.Server):
    """uvicorn.Server sin manejadores de señales (se ejecuta fuera del hilo principal)."""

    def install_signal_handlers(self) -> None:  # uvicorn antiguo
        return None

    @contextlib.contextmanager
    def capture_signals(self) -> Iterator[None]:  # uvicorn >= 0.29
        yield


class ThreadedServer:
    def __init__(self, app: Any, host: str = "127.0.0.1", port: int = 8000,
                 log_config: Any = uvicorn.config.LOGGING_CONFIG) -> None:
        self.host = host
        self.port = port
        config = uvicorn.Config(app, host=host, port=port, log_level="info", http="h11",
                                ws="websockets", lifespan="on", log_config=log_config)
        self.server = _Server(config)
        self._thread: Optional[threading.Thread] = None

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def _run(self) -> None:
        try:
            with asyncio.Runner(loop_factory=loop_factory()) as runner:
                runner.run(self.server.serve())
        except BaseException:  # el hilo muere; start() lo detecta
            import logging
            logging.getLogger(__name__).exception("El servidor se detuvo con un error")

    def start(self, timeout: float = 15.0) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, name="pitwall-server", daemon=True)
        self._thread.start()
        deadline = threading.Event()
        waited = 0.0
        while waited < timeout:
            if self.server.started:
                return
            if not self._thread.is_alive():
                raise RuntimeError(f"El servidor terminó antes de arrancar en {self.url} "
                                   "(¿puerto ocupado?)")
            deadline.wait(0.05)
            waited += 0.05
        self.server.should_exit = True
        raise RuntimeError(f"El servidor no arrancó en {timeout:g} s ({self.url})")

    def stop(self, timeout: float = 10.0) -> None:
        self.server.should_exit = True
        t = self._thread
        if t is not None and t.is_alive() and t is not threading.current_thread():
            t.join(timeout)
