"""Desktop launcher helpers (no GUI is opened here)."""
import logging
import sys

import pytest

from backend import desktop

ORIGIN = "http://127.0.0.1:8000"


@pytest.mark.parametrize("href, expected", [
    ("https://github.com/Hugororo2003/pitwall", True),
    ("http://example.com/x", True),
    ("mailto:someone@example.com", True),
    ("http://127.0.0.1:8000/app.html", False),
    ("http://127.0.0.1:8765/app.html", True),  # different port = different origin
    ("/app.html", False),
    ("app.html?x=1", False),
    ("#ayuda", False),
    ("javascript:void(0)", False),
    ("", False),
])
def test_is_external_url(href, expected):
    assert desktop.is_external_url(href, ORIGIN) is expected


def test_api_only_opens_safe_schemes(monkeypatch):
    opened = []
    monkeypatch.setattr(desktop.webbrowser, "open", lambda url, *a, **k: opened.append(url) or True)
    api = desktop.Api()
    assert api.open_external("https://github.com/Hugororo2003/pitwall") is True
    assert api.open_external("file:///C:/Windows/System32/calc.exe") is False
    assert api.open_external("javascript:alert(1)") is False
    assert opened == ["https://github.com/Hugororo2003/pitwall"]


@pytest.fixture
def clean_root_logger():
    root = logging.getLogger()
    before = list(root.handlers)
    yield root
    for h in root.handlers[:]:
        if h not in before:
            root.removeHandler(h)
            h.close()


def test_setup_logging_writes_file_and_survives_missing_streams(tmp_path, monkeypatch, clean_root_logger):
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    log_file = desktop.setup_logging(tmp_path / "logs")
    desktop.setup_logging(tmp_path / "logs")  # idempotent
    logging.getLogger("pitwall.test").info("hola desde el test")
    print("print sin consola")  # must not crash in a windowed build
    sys.stderr.write("stderr sin consola\n")
    for h in clean_root_logger.handlers:
        h.flush()
    sys.stdout.flush(), sys.stderr.flush()
    text = log_file.read_text(encoding="utf-8")
    assert "hola desde el test" in text
    assert "print sin consola" in text and "stderr sin consola" in text
    assert text.count("hola desde el test") == 1  # no duplicate handlers


def test_single_instance_lock():
    name = "pitwall-test-instance"
    first = desktop.acquire_single_instance(name)
    assert first is not None
    try:
        assert desktop.acquire_single_instance(name) is None
    finally:
        desktop.release_single_instance(first)
    again = desktop.acquire_single_instance(name)
    assert again is not None
    desktop.release_single_instance(again)


def test_links_script_guards_double_install():
    js = desktop.EXTERNAL_LINKS_JS
    assert "open_external" in js and "__pitwallLinks" in js and "preventDefault" in js
