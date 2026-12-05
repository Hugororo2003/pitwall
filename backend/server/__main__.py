"""Run the panel: python -m backend.server  (serves http://127.0.0.1:8000)."""
import asyncio
import sys
from typing import Callable, Optional

import uvicorn

from .app import create_app


def loop_factory() -> Optional[Callable[[], asyncio.AbstractEventLoop]]:
    """Event loop factory for the current platform.

    On Windows the default ProactorEventLoop is fragile: when clients reset
    connections abruptly its accept loop can die with WinError 64 (server
    alive but port dead) and it spams noisy 10054 reset tracebacks. The
    SelectorEventLoop does not have these problems. None = asyncio default.
    """
    if sys.platform == "win32":
        return asyncio.SelectorEventLoop
    return None


def main() -> None:
    config = uvicorn.Config(create_app(), host="127.0.0.1", port=8000, log_level="info")
    server = uvicorn.Server(config)
    factory = loop_factory()
    try:
        if factory is not None:
            with asyncio.Runner(loop_factory=factory) as runner:
                runner.run(server.serve())
        else:
            server.run()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
