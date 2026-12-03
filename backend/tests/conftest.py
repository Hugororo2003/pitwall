import json
from pathlib import Path

import pytest

from backend.feed.convert import convert_session

FIXTURE = Path(__file__).parent / "fixtures" / "bahrain_2024_race"
ENDPOINTS = ("drivers", "laps", "stints", "pit", "position", "intervals", "race_control", "weather")


class FixtureClient:
    """Stands in for OpenF1Client: serves the trimmed fixture, no network."""

    def fetch_session(self, session_key):
        return {ep: json.loads((FIXTURE / f"{ep}.json").read_text(encoding="utf-8")) for ep in ENDPOINTS}


@pytest.fixture(scope="session")
def session_row():
    return json.loads((FIXTURE / "session.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def raw():
    return FixtureClient().fetch_session(9472)


@pytest.fixture(scope="session")
def events(session_row, raw):
    return convert_session(session_row, raw)


@pytest.fixture(scope="session")
def official():
    data = json.loads((FIXTURE / "jolpica_results.json").read_text(encoding="utf-8"))
    rows = data["results"] if isinstance(data, dict) else data
    return {r["code"]: r["position"] for r in rows}
