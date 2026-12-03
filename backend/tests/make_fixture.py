"""Build the trimmed test fixture from the local OpenF1 cache + Jolpica classification.

Usage: python -m backend.tests.make_fixture [session_key] [year] [round]
Default: 2024 Bahrain GP race (session_key 9472, round 1). Intervals are sampled (every Nth row).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

from ..feed.openf1 import OpenF1Client

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "bahrain_2024_race"
INTERVAL_STRIDE = 8
DROP = {"meeting_key", "session_key"}


def slim(rows):
    return [{k: v for k, v in r.items() if k not in DROP} for r in rows]


def main(session_key: int = 9472, year: int = 2024, rnd: int = 1) -> None:
    client = OpenF1Client()
    data = client.fetch_session(session_key)
    sess = next(s for s in client._get("sessions", {"session_key": session_key}))
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    (FIXTURE_DIR / "session.json").write_text(json.dumps(sess), encoding="utf-8")
    for ep, rows in data.items():
        if ep == "intervals":
            rows = sorted(rows, key=lambda r: r["date"])
            keep, last = [], {}
            for i, r in enumerate(rows):
                last[r["driver_number"]] = r
                if i % INTERVAL_STRIDE == 0:
                    keep.append(r)
            keep.extend(r for r in last.values() if r not in keep)  # always keep each driver's final row
            rows = sorted(keep, key=lambda r: r["date"])
        if ep == "drivers":
            rows = [{k: v for k, v in r.items() if k != "headshot_url"} for r in rows]
        (FIXTURE_DIR / f"{ep}.json").write_text(json.dumps(slim(rows), separators=(",", ":")), encoding="utf-8")
    out = FIXTURE_DIR / "jolpica_results.json"
    try:
        jol = httpx.get(f"https://api.jolpi.ca/ergast/f1/{year}/{rnd}/results.json", timeout=30).json()
        res = jol["MRData"]["RaceTable"]["Races"][0]["Results"]
        slim_res = [{"position": int(r["position"]), "number": int(r["number"]), "code": r["Driver"]["code"],
                     "laps": int(r["laps"]), "status": r["status"]} for r in res]
        out.write_text(json.dumps(slim_res, indent=1), encoding="utf-8")
    except httpx.HTTPError as exc:  # keep the existing (hand-entered) classification file
        print(f"Jolpica unavailable ({exc!r}); keeping existing {out.name}")
    total = sum(f.stat().st_size for f in FIXTURE_DIR.iterdir())
    print(f"fixture written to {FIXTURE_DIR} ({total/1024:.0f} KiB)")


if __name__ == "__main__":
    a = [int(x) for x in sys.argv[1:]]
    main(*a)
