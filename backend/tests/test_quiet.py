"""Windows prints a harmless traceback when the browser drops a connection; it must be hidden,
while every other loop error still reaches the console."""
import asyncio

from fastapi.testclient import TestClient

from backend.server.app import create_app
from backend.server.quiet import install_quiet_handler, is_connection_reset_noise


def test_predicate_only_matches_connection_resets():
    assert is_connection_reset_noise({"exception": ConnectionResetError(10054, "reset")})
    assert is_connection_reset_noise({"exception": ConnectionAbortedError()})
    assert not is_connection_reset_noise({"exception": ValueError("real bug")})
    assert not is_connection_reset_noise({"message": "no exception at all"})


def test_handler_drops_noise_and_forwards_real_errors():
    loop = asyncio.new_event_loop()
    seen = []
    loop.set_exception_handler(lambda _loop, ctx: seen.append(ctx))
    try:
        install_quiet_handler(loop)
        loop.call_exception_handler({"message": "noise", "exception": ConnectionResetError(10054, "x")})
        loop.call_exception_handler({"message": "real", "exception": RuntimeError("boom")})
    finally:
        loop.close()
    assert [c["message"] for c in seen] == ["real"]


def test_handler_falls_back_to_default_handler(monkeypatch):
    loop = asyncio.new_event_loop()
    seen = []
    monkeypatch.setattr(loop, "default_exception_handler", lambda ctx: seen.append(ctx))
    try:
        install_quiet_handler(loop)
        loop.call_exception_handler({"message": "noise", "exception": ConnectionResetError()})
        loop.call_exception_handler({"message": "real", "exception": RuntimeError("boom")})
    finally:
        loop.close()
    assert [c["message"] for c in seen] == ["real"]


def test_app_installs_the_handler_on_startup():
    with TestClient(create_app(loader=lambda req: [])) as client:
        handler = client.portal.call(lambda: asyncio.get_running_loop().get_exception_handler())
    assert handler is not None


def test_windows_runs_on_selector_loop(monkeypatch):
    """Proactor's accept loop dies on WinError 64 when clients reset; Windows must use selectors."""
    from backend.server import __main__ as entry

    monkeypatch.setattr(entry.sys, "platform", "win32")
    assert entry.loop_factory() is asyncio.SelectorEventLoop
    monkeypatch.setattr(entry.sys, "platform", "linux")
    assert entry.loop_factory() is None
