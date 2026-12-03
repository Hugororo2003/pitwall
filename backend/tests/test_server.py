"""Panel server: replay over REST + WebSocket, using the Bahrain fixture (no network)."""
import json
import time

import pytest
from fastapi.testclient import TestClient

from backend.server.app import create_app

START = {"year": 2024, "country": "Bahrain", "session": "Race"}


@pytest.fixture
def client(events):
    # Inject the fixture-based events instead of the OpenF1 loader.
    app = create_app(loader=lambda req: events)
    with TestClient(app) as c:  # `with` runs the lifespan (publisher task)
        yield c


def _start(client, **extra):
    body = {**START, "speed": "max", "total_laps": 57, **extra}
    r = client.post("/api/replay/start", json=body)
    assert r.status_code == 200, r.text


def _until(ws, pred, limit=5000):
    """Receive snapshots (raw text) until pred(snapshot) is true. Bounded so a bug fails, not hangs."""
    for _ in range(limit):
        text = ws.receive_text()
        snap = json.loads(text)
        if pred(snap):
            return text, snap
    raise AssertionError("predicate never satisfied")


def test_max_speed_replay_ends_with_official_order(client):
    _start(client)
    with client.websocket_connect("/ws") as ws:
        _, snap = _until(ws, lambda s: s["replay"]["finished"])
    codes = [row["code"] for row in snap["tower"]]
    assert codes[:5] == ["VER", "PER", "SAI", "LEC", "RUS"]
    assert len(codes) == 20
    assert snap["session"]["lap"] == 57
    assert snap["session"]["total_laps"] == 57


def test_snapshot_is_strict_json_with_expected_keys(client):
    _start(client)
    with client.websocket_connect("/ws") as ws:
        text, snap = _until(ws, lambda s: s["replay"]["finished"])
    # strict JSON: no NaN/Infinity tokens
    json.loads(text, parse_constant=lambda c: pytest.fail(f"non-JSON token {c}"))
    assert {"session", "tower", "race_control", "replay"} <= set(snap)
    assert {"name", "country", "year", "lap", "total_laps", "track_status", "weather"} <= set(snap["session"])
    assert {"speed", "paused", "offset_seconds"} <= set(snap["replay"])
    assert snap["replay"]["speed"] == "max"
    assert isinstance(snap["replay"]["offset_seconds"], float)
    assert 0 < len(snap["race_control"]) <= 30
    rc = snap["race_control"][-1]
    assert {"ts", "lap", "category", "flag", "message"} <= set(rc)
    assert isinstance(rc["ts"], str)  # datetime serialised as ISO string
    row = snap["tower"][0]
    assert {"pos", "no", "code", "gap", "int", "last", "best", "tyre", "stops", "in_pit", "retired"} <= set(row)
    assert row["colour"] is None or row["colour"].startswith("#")


def test_pause_freezes_state_and_resume_advances_it(client):
    # 1x speed from 10 minutes into the race: paced, so pausing is observable.
    _start(client, speed="1x", start_offset=600)
    with client.websocket_connect("/ws") as ws:
        assert client.post("/api/replay/control", json={"action": "pause"}).status_code == 200
        _until(ws, lambda s: s["replay"]["paused"])
        before = client.get("/api/state").json()["replay"]["offset_seconds"]
        time.sleep(1.5)
        after = client.get("/api/state").json()["replay"]["offset_seconds"]
        assert after == before, "state advanced while paused"

        assert client.post("/api/replay/control", json={"action": "resume"}).status_code == 200
        _until(ws, lambda s: not s["replay"]["paused"] and s["replay"]["offset_seconds"] > before + 1.0)


def test_control_without_replay_is_409(client):
    r = client.post("/api/replay/control", json={"action": "pause"})
    assert r.status_code == 409


def test_alerts_in_snapshot_and_state_endpoint(client):
    _start(client)
    with client.websocket_connect("/ws") as ws:
        _, snap = _until(ws, lambda s: s["replay"]["finished"])
    assert snap["alerts"], "the Bahrain replay should have produced alerts"
    a = snap["alerts"][0]
    assert {"id", "type", "priority", "drivers", "lap", "text", "timestamp"} <= set(a)
    assert a["priority"] in ("alta", "media", "baja")
    ids = [x["id"] for x in snap["alerts"]]
    assert len(ids) == len(set(ids))
    assert client.get("/api/state").json()["alerts"] == snap["alerts"]


def test_favourites_endpoint_and_empty_state(client):
    assert client.get("/api/state").json()["alerts"] == []
    r = client.post("/api/favourites", json={"drivers": [1, 16], "only": True})
    assert r.status_code == 200
    _start(client)
    with client.websocket_connect("/ws") as ws:
        _, snap = _until(ws, lambda s: s["replay"]["finished"])
    assert all((not a["drivers"]) or {1, 16} & set(a["drivers"]) for a in snap["alerts"])


def test_root_redirects_to_panel_when_web_dist_is_built(events, tmp_path, monkeypatch):
    import backend.server.app as appmod

    (tmp_path / "app.html").write_text("<html></html>")
    (tmp_path / "index.html").write_text("<html>landing</html>")
    monkeypatch.setattr(appmod, "WEB_DIST", tmp_path)
    with TestClient(create_app(loader=lambda req: events)) as c:
        r = c.get("/", follow_redirects=False)
        assert r.status_code in (302, 307)
        assert r.headers["location"] == "/app.html"
        assert c.get("/app.html").status_code == 200
