"""OpenF1 locks unauthenticated access while an F1 session is live: replays must explain it
in Spanish, and races already in the cache must keep working without any request."""
import json
import shutil

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.feed import openf1, replay
from backend.feed.openf1 import LIVE_LOCK_MESSAGE, OpenF1Client, OpenF1LiveLock, Throttle
from backend.server import app as appmod
from backend.server import sources
from backend.tests.conftest import ENDPOINTS, FIXTURE

LOCK_BODY = {"detail": "Live F1 session in progress, access restricted to authenticated users."}


def _client(tmp_path, handler):
    """Real OpenF1Client over a fake transport; records every requested URL."""
    calls = []

    def wrapped(request):
        calls.append(str(request.url))
        return handler(request)

    http = httpx.Client(transport=httpx.MockTransport(wrapped))
    c = OpenF1Client(cache_dir=tmp_path, throttle=Throttle(per_second=1000, per_minute=10_000), http=http)
    return c, calls


def _locked(status):
    return lambda request: httpx.Response(status, json=LOCK_BODY)


def _cache_fixture_race(cache_dir, with_session_json=True):
    d = cache_dir / "openf1" / "9472"
    d.mkdir(parents=True)
    for ep in ENDPOINTS:
        shutil.copy(FIXTURE / f"{ep}.json", d / f"{ep}.json")
    if with_session_json:
        shutil.copy(FIXTURE / "session.json", d / "session.json")
    return d


def test_message_is_spanish_and_explains_what_still_works():
    assert str(OpenF1LiveLock()) == LIVE_LOCK_MESSAGE
    assert "directo" in LIVE_LOCK_MESSAGE.lower()
    assert "repeticiones" in LIVE_LOCK_MESSAGE


@pytest.mark.parametrize("status", [401, 403])
def test_get_raises_live_lock_without_retrying(tmp_path, status):
    c, calls = _client(tmp_path, _locked(status))
    with pytest.raises(OpenF1LiveLock):
        c._get("sessions", {"year": 2024, "session_name": "Race"})
    assert len(calls) == 1


def test_other_http_errors_are_not_reported_as_live_lock(tmp_path):
    c, _ = _client(tmp_path, lambda r: httpx.Response(500, text="boom"))
    with pytest.raises(httpx.HTTPStatusError):
        c._get("sessions", {"year": 2024})


def test_cached_race_by_session_key_makes_no_requests(tmp_path):
    _cache_fixture_race(tmp_path)
    c, calls = _client(tmp_path, _locked(401))
    events = replay.OpenF1ReplaySource(session_key=9472, client=c).load()
    assert events and calls == []


def test_session_info_found_in_cached_season_list(tmp_path):
    """Races downloaded before this fix have no session.json; the season list covers them."""
    d = _cache_fixture_race(tmp_path, with_session_json=False)
    row = json.loads((FIXTURE / "session.json").read_text(encoding="utf-8"))
    (tmp_path / "openf1" / "sessions_2024_Race.json").write_text(json.dumps([row]), encoding="utf-8")
    c, calls = _client(tmp_path, _locked(401))
    events = replay.OpenF1ReplaySource(session_key=9472, client=c).load()
    assert events and calls == []
    assert json.loads((d / "session.json").read_text(encoding="utf-8"))["session_key"] == 9472


def test_session_info_is_fetched_once_then_cached(tmp_path):
    row = json.loads((FIXTURE / "session.json").read_text(encoding="utf-8"))
    c, calls = _client(tmp_path, lambda r: httpx.Response(200, json=[row]))
    assert c.session_info(9472)["date_start"] == row["date_start"]
    assert c.session_info(9472)["session_key"] == 9472
    assert len(calls) == 1


def test_uncached_race_during_live_session_raises_live_lock(tmp_path):
    c, _ = _client(tmp_path, _locked(401))
    with pytest.raises(OpenF1LiveLock):
        replay.OpenF1ReplaySource(session_key=9472, client=c).load()


# ------------------------------------------------------------------ HTTP API
@pytest.fixture
def locked_api(tmp_path, monkeypatch):
    """The real app and loader, with every OpenF1Client hitting a locked OpenF1."""
    def factory(*args, **kwargs):
        return _client(tmp_path, _locked(401))[0]

    monkeypatch.setattr(sources, "OpenF1Client", factory)
    monkeypatch.setattr(replay, "OpenF1Client", factory)
    monkeypatch.setattr(openf1, "OpenF1Client", factory)
    with TestClient(appmod.create_app()) as client:
        yield client, tmp_path


def test_api_sessions_returns_503_with_spanish_message(locked_api):
    client, _ = locked_api
    r = client.get("/api/sessions", params={"year": 2025})
    assert r.status_code == 503
    assert r.json()["detail"] == LIVE_LOCK_MESSAGE


def test_api_start_uncached_returns_503_with_spanish_message(locked_api):
    client, _ = locked_api
    r = client.post("/api/replay/start", json={"session_key": 9472, "speed": "max"})
    assert r.status_code == 503
    assert r.json()["detail"] == LIVE_LOCK_MESSAGE


def test_api_start_cached_race_still_works_during_live_session(locked_api):
    client, cache = locked_api
    _cache_fixture_race(cache)
    r = client.post("/api/replay/start", json={"session_key": 9472, "speed": "max"})
    assert r.status_code == 200, r.text
    assert r.json()["events"] > 0


def test_api_sessions_cached_season_still_works_during_live_session(locked_api):
    client, cache = locked_api
    row = json.loads((FIXTURE / "session.json").read_text(encoding="utf-8"))
    (cache / "openf1").mkdir(parents=True)
    (cache / "openf1" / "sessions_2024_Race.json").write_text(json.dumps([row]), encoding="utf-8")
    r = client.get("/api/sessions", params={"year": 2024})
    assert r.status_code == 200
    assert r.json()[0]["session_key"] == 9472
