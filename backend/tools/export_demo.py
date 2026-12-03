"""Export a past race as a static demo: python -m backend.tools.export_demo --year 2024 --country Bahrain

Drives the same Run (state + alert engine) the server uses, without sleeping or sockets, and keeps
the snapshot dict the WebSocket would send every N seconds of race time (plus the final state).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Sequence

from ..feed import events as ev
from ..server.session import ALERT_TAIL, RC_TAIL, Run, build_snapshot, jsonable

MAX_BYTES = 3_000_000


TOWER_COLS = ["pos", "no", "gap", "int", "last", "best", "lap", "tyre", "age", "new", "stops",
              "in_pit", "retired"]
STATIC_COLS = ("code", "team", "colour")  # per driver, moved out of the frames




def export_frames(events: Sequence[ev.FeedEvent], every: float = 5.0,
                  total_laps: Optional[int] = None) -> dict:
    """Run all events through state/alerts and sample snapshots every `every` race seconds.

    To keep the file small the frames are a lossless, de-duplicated form of the WebSocket snapshot:
    alerts and race-control messages are append-only, so they are stored once at document level and
    each frame only keeps how many of them existed (`na`, `nr`). Tower rows are arrays (TOWER_COLS)
    and the per-driver constants live in `drivers`. `expand_frame` rebuilds the exact snapshot.
    """
    run = Run(events, float("inf"), total_laps=total_laps)
    snaps: list = []
    next_at = 0.0
    last_offset = -1.0
    for e in run.events:
        run.apply(e)
        off = run.offset()
        if off >= next_at and run.anchor is not None and e.ts >= run.anchor:
            snaps.append(_sample(run))
            last_offset = off
            next_at = (off // every + 1) * every
    run.finished = True
    final = _sample(run)
    if snaps and run.offset() == last_offset:
        snaps[-1] = final  # same instant: keep the finished flag
    else:
        snaps.append(final)

    drivers: dict = {}
    frames = []
    for na, nr, snap in snaps:
        for row in snap["tower"]:
            drivers.setdefault(str(row["no"]), {k: row[k] for k in STATIC_COLS})
        frames.append({"t": snap["replay"]["offset_seconds"], "session": snap["session"],
                       "tower": [[row[c] for c in TOWER_COLS] for row in snap["tower"]],
                       "na": na, "nr": nr, "done": snap["replay"]["finished"]})
    sess = frames[-1]["session"] or {}
    return {
        "event": sess.get("name") or sess.get("country") or "",
        "columns": TOWER_COLS, "drivers": drivers, "frames": frames,
        "alerts": jsonable(list(run.alerts.history)),
        "race_control": jsonable([
            {"ts": e.ts, "lap": e.lap, "category": e.category, "flag": e.flag, "message": e.message}
            for e in run.state.race_control]),
    }


def _sample(run: Run) -> tuple:
    return len(run.alerts.history), len(run.state.race_control), jsonable(build_snapshot(run))


def expand_frame(doc: dict, i: int) -> dict:
    """Rebuild the snapshot the server would have sent for frame `i` of an exported document."""
    f = doc["frames"][i]
    cols = doc["columns"]
    tower = []
    for arr in f["tower"]:
        row = dict(zip(cols, arr))
        row.update(doc["drivers"][str(row["no"])])
        tower.append(row)
    return {"session": f["session"], "tower": tower,
            "race_control": doc["race_control"][:f["nr"]][-RC_TAIL:],
            "alerts": doc["alerts"][:f["na"]][-ALERT_TAIL:],
            "replay": {"speed": None, "paused": False, "offset_seconds": f["t"],
                       "finished": f["done"], "error": None}}


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def build_demo(events: Sequence[ev.FeedEvent], year: int, country: str, session: str = "Race",
               every: float = 5.0, total_laps: Optional[int] = None) -> tuple:
    """Return (document, json_text), raising `every` until the file fits MAX_BYTES."""
    while True:
        out = export_frames(events, every, total_laps)
        doc = {"version": 1,
               "meta": {"year": year, "country": country, "event": out["event"], "session": session,
                        "source": "OpenF1", "every": every,
                        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
               "columns": out["columns"], "drivers": out["drivers"], "frames": out["frames"],
               "alerts": out["alerts"], "race_control": out["race_control"]}
        text = json.dumps(doc, separators=(",", ":"), allow_nan=False, ensure_ascii=False)
        if len(text.encode("utf-8")) <= MAX_BYTES or every >= 120:
            return doc, text
        every = every * 1.5 if every >= 10 else 10


def update_index(directory: Path, slug: str, title: str) -> None:
    path = directory / "index.json"
    items = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    items = [i for i in items if i.get("slug") != slug] + [{"slug": slug, "title": title}]
    path.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--country", required=True)
    ap.add_argument("--session", default="Race")
    ap.add_argument("--every", type=float, default=5.0, help="seconds of race time between frames")
    ap.add_argument("--laps", type=int, default=None, help="total laps if the feed lacks it")
    ap.add_argument("--out", default=None, help="default web/public/demo/<year>-<country>.json")
    a = ap.parse_args(argv)

    from ..feed.replay import OpenF1ReplaySource
    src = OpenF1ReplaySource(year=a.year, country=a.country, session_name=a.session)
    events = src.load()
    slug = slugify(f"{a.year}-{a.country}")
    out = Path(a.out) if a.out else Path("web/public/demo") / f"{slug}.json"
    doc, text = build_demo(events, a.year, a.country, a.session, a.every, a.laps)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    title = f"{doc['meta']['event'] or a.country} {a.year}"
    update_index(out.parent, out.stem, title)
    print(f"{out}: {len(doc['frames'])} frames, every {doc['meta']['every']:g}s, "
          f"{len(text.encode('utf-8')) / 1e6:.2f} MB", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
