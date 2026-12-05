"""Browser launcher (Linux .deb): UI choice, idle shutdown, running-instance hand-off."""
import json
import sys

import pytest

from backend import desktop


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.mark.parametrize("platform, env, expected", [
    ("win32", None, "window"),
    ("linux", None, "browser"),
    ("darwin", None, "browser"),
    ("win32", "browser", "browser"),
    ("linux", "window", "window"),
    ("linux", "nonsense", "browser"),
])
def test_ui_mode(monkeypatch, platform, env, expected):
    monkeypatch.setattr(sys, "platform", platform)
    if env is None:
        monkeypatch.delenv("PITWALL_UI", raising=False)
    else:
        monkeypatch.setenv("PITWALL_UI", env)
    assert desktop.ui_mode() == expected


def test_idle_watch_waits_for_grace_after_last_tab_closes():
    clock = FakeClock()
    w = desktop.IdleWatch(grace=120, startup_grace=300, clock=clock)
    assert w.update(1) is False          # panel open
    clock.t += 1000
    assert w.update(2) is False          # open for a long time: never exits
    assert w.update(0) is False          # tab just closed
    clock.t += 119
    assert w.update(0) is False
    assert w.update(1) is False          # reload/reopen within grace resets it
    clock.t += 200
    assert w.update(0) is False
    clock.t += 120
    assert w.update(0) is True


def test_idle_watch_startup_grace_when_browser_never_connects():
    clock = FakeClock()
    w = desktop.IdleWatch(grace=120, startup_grace=300, clock=clock)
    clock.t += 299
    assert w.update(0) is False          # slow browser start must not kill the server
    clock.t += 1
    assert w.update(0) is True


def test_server_info_roundtrip_and_corruption(tmp_path):
    assert desktop.read_server_info(tmp_path) is None
    desktop.write_server_info(tmp_path / "nuevo", 8765)
    assert desktop.read_server_info(tmp_path / "nuevo") == 8765
    assert json.loads((tmp_path / "nuevo" / "server.json").read_text())["port"] == 8765
    (tmp_path / "nuevo" / "server.json").write_text("{roto", encoding="utf-8")
    assert desktop.read_server_info(tmp_path / "nuevo") is None
    desktop.clear_server_info(tmp_path / "nuevo")
    desktop.clear_server_info(tmp_path / "nuevo")  # idempotent
    assert desktop.read_server_info(tmp_path / "nuevo") is None


def test_main_dispatches_by_ui_mode(monkeypatch):
    calls = []
    monkeypatch.setattr(desktop, "run_browser_mode", lambda: calls.append("browser") or 0)
    monkeypatch.setattr(desktop, "run_window_mode", lambda: calls.append("window") or 0)
    monkeypatch.setenv("PITWALL_UI", "browser")
    assert desktop.main() == 0
    monkeypatch.setenv("PITWALL_UI", "window")
    assert desktop.main() == 0
    assert calls == ["browser", "window"]


def test_second_instance_opens_existing_panel(monkeypatch, tmp_path):
    """With an instance already running, launching again only opens the browser on its port."""
    monkeypatch.setenv("PITWALL_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PITWALL_UI", "browser")
    monkeypatch.delenv("PITWALL_NO_BROWSER", raising=False)
    opened = []
    monkeypatch.setattr(desktop.webbrowser, "open", lambda url, *a, **k: opened.append(url) or True)
    monkeypatch.setattr(desktop, "acquire_single_instance", lambda *a, **k: None)  # someone else holds it
    monkeypatch.setattr(desktop, "setup_logging", lambda d: tmp_path / "x.log")
    desktop.write_server_info(tmp_path, 8766)
    assert desktop.run_browser_mode() == 0
    assert opened == ["http://127.0.0.1:8766/app.html"]
