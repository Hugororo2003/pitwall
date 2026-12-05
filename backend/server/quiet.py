"""Silence harmless connection-reset noise from asyncio on Windows.

When a browser drops a connection, the ProactorEventLoop logs a scary
"ConnectionResetError: [WinError 10054]" traceback from
``_ProactorBasePipeTransport._call_connection_lost`` (Python bug bpo-39010).
It is harmless but alarms non-technical users, so we ignore it here.
"""
from __future__ import annotations

import asyncio


def is_connection_reset_noise(context: dict) -> bool:
    """True when the loop context carries a connection reset/abort error."""
    return isinstance(
        context.get("exception"), (ConnectionResetError, ConnectionAbortedError)
    )


def install_quiet_handler(loop: asyncio.AbstractEventLoop) -> None:
    """Install an exception handler that drops reset noise, delegating the rest."""
    previous = loop.get_exception_handler()

    def handler(lp: asyncio.AbstractEventLoop, context: dict) -> None:
        if is_connection_reset_noise(context):
            return
        if previous is not None:
            previous(lp, context)
        else:
            lp.default_exception_handler(context)

    loop.set_exception_handler(handler)
