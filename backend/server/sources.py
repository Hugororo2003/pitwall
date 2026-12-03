"""Data access for the server: race list (OpenF1 sessions call, cached) and replay event loading."""
from __future__ import annotations

import json
from typing import Any, List, Optional

from ..feed import events as ev
from ..feed.openf1 import OpenF1Client
from ..feed.replay import OpenF1ReplaySource


def list_races(year: int, client: Optional[OpenF1Client] = None) -> List[dict]:
    """Race sessions of a season, oldest first. Uses the same on-disk cache as the CLI."""
    client = client or OpenF1Client()
    d = client.cache_dir / "openf1"
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"sessions_{year}_Race.json"
    if path.exists():
        rows = json.loads(path.read_text(encoding="utf-8"))
    else:
        rows = client._get("sessions", {"year": year, "session_name": "Race"})
        path.write_text(json.dumps(rows), encoding="utf-8")
    out = [{
        "session_key": r.get("session_key"), "year": r.get("year"),
        "country": r.get("country_name") or "", "location": r.get("location") or "",
        "circuit": r.get("circuit_short_name") or "", "date_start": r.get("date_start"),
    } for r in rows if not r.get("is_cancelled")]
    out.sort(key=lambda r: r["date_start"] or "")
    return out


def load_replay_events(req: Any) -> List[ev.FeedEvent]:
    """Default loader for POST /api/replay/start (blocking; runs in a worker thread).

    Prefers an explicit session_key; otherwise looks up year + session + country.
    """
    if req.session_key:
        src = OpenF1ReplaySource(session_key=req.session_key)
    elif req.year:
        src = OpenF1ReplaySource(year=req.year, country=req.country, session_name=req.session)
    else:
        raise ValueError("Give session_key or year + country")
    return list(src.load())
