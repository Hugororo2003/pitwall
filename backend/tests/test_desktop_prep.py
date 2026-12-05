"""Desktop packaging prep: per-user data paths, single version source, threaded server, port pick."""
import json
import socket
import sys
from pathlib import Path

import httpx
import pytest

from backend import paths
from backend.version import __version__

REPO = Path(__file__).resolve().parents[2]


# ------------------------------------------------------------------ paths
def test_dev_layout_is_unchanged(monkeypatch):
    monkeypatch.delenv("PITWALL_DATA_DIR", raising=False)
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert not paths.is_frozen()
    assert paths.resource_dir() == REPO
    assert paths.data_dir() == REPO / "data"
    assert paths.cache_dir() == REPO / "data" / "cache"
    assert paths.recordings_dir() == REPO / "data" / "live_recordings"
    assert paths.web_dist() == REPO / "web" / "dist"


def test_env_var_overrides_data_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("PITWALL_DATA_DIR", str(tmp_path))
    assert paths.data_dir() == tmp_path
    assert paths.cache_dir() == tmp_path / "cache"
    assert paths.logs_dir() == tmp_path / "logs"


def test_frozen_uses_bundle_and_per_user_dir(monkeypatch, tmp_path):
    monkeypatch.delenv("PITWALL_DATA_DIR", raising=False)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "bundle"), raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    assert paths.is_frozen()
    assert paths.web_dist() == tmp_path / "bundle" / "web" / "dist"
    d = paths.data_dir()
    assert d.name == "pitwall"
    assert REPO not in d.parents  # never write next to the installed program
    if sys.platform == "win32":
        assert d == tmp_path / "local" / "pitwall"


def test_data_dir_is_not_created_on_lookup(monkeypatch, tmp_path):
    monkeypatch.setenv("PITWALL_DATA_DIR", str(tmp_path / "nope"))
    paths.data_dir(), paths.cache_dir()
    assert not (tmp_path / "nope").exists()


# ------------------------------------------------------------------ version
def test_backend_version_matches_package_json():
    pkg = json.loads((REPO / "web" / "package.json").read_text(encoding="utf-8"))
    assert __version__ == pkg["version"]


def test_version_endpoint_and_user_agent():
    from fastapi.testclient import TestClient
    from backend.feed.openf1 import OpenF1Client
    from backend.server.app import create_app

    with TestClient(create_app(loader=lambda req: [])) as client:
        assert client.get("/api/version").json() == {"version": __version__}
    assert OpenF1Client()._http.headers["User-Agent"] == f"pitwall/{__version__}"


def test_runtime_requirements_have_no_test_tools():
    runtime = (REPO / "requirements.txt").read_text(encoding="utf-8").lower()
    assert "pytest" not in runtime and "pyinstaller" not in runtime
    assert "pytest" in (REPO / "requirements-dev.txt").read_text(encoding="utf-8").lower()
    build = (REPO / "requirements-build.txt").read_text(encoding="utf-8").lower()
    assert "pyinstaller" in build and "pywebview" in build


# ------------------------------------------------------------------ server in a thread
def test_pick_port_skips_busy_candidates():
    from backend.server.runner import pick_port

    busy = socket.socket()
    busy.bind(("127.0.0.1", 0))
    busy.listen()
    taken = busy.getsockname()[1]
    try:
        free = pick_port(candidates=(taken,))  # all candidates busy → OS-assigned
        assert free != taken and free > 0
        assert pick_port(candidates=(taken, free)) == free
    finally:
        busy.close()


def test_threaded_server_starts_serves_and_stops():
    from backend.server.app import create_app
    from backend.server.runner import ThreadedServer, pick_port

    srv = ThreadedServer(create_app(loader=lambda req: []), port=pick_port(candidates=()))
    srv.start(timeout=15)
    try:
        r = httpx.get(srv.url + "/api/version", timeout=5)
        assert r.status_code == 200 and r.json()["version"] == __version__
    finally:
        srv.stop(timeout=10)
    srv.stop()  # idempotent
    with pytest.raises(httpx.TransportError):
        httpx.get(srv.url + "/api/version", timeout=2)


def test_threaded_server_reports_port_in_use():
    from backend.server.app import create_app
    from backend.server.runner import ThreadedServer

    busy = socket.socket()
    busy.bind(("127.0.0.1", 0))
    busy.listen()
    try:
        srv = ThreadedServer(create_app(loader=lambda req: []), port=busy.getsockname()[1])
        with pytest.raises(RuntimeError):
            srv.start(timeout=10)
    finally:
        busy.close()
