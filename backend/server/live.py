"""Live mode for the panel: POST /api/live/start feeds the SessionManager from the official live feed
(or from a recorded live session) through the same RaceState pipeline as a replay.

Kept separate from app.py/session.py: it reuses SessionManager._drive by giving the Run a
streaming engine in place of the ReplayEngine.
"""
from __future__ import annotations

import asyncio
from typing import Callable, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from ..feed.live import RECORDINGS_DIR, LiveSource, RecordedSource
from ..feed.replay import parse_speed
from .session import Run, SessionManager


class LiveEngine:
    """Looks like a ReplayEngine to Run/_drive but streams from a FeedSource (no pacing, no seeking)."""

    def __init__(self, source) -> None:
        self.source = source

    def pause(self) -> None:
        pass

    def resume(self) -> None:
        pass

    def race_start(self):
        return None

    async def __aiter__(self):
        async for e in self.source.events():
            yield e


class LiveStartRequest(BaseModel):
    record: bool = False  # also save raw messages to <datos>/live_recordings/
    recording: Optional[str] = None  # file name inside <datos>/live_recordings/: replay it as "live"
    speed: str = "max"  # only used with `recording`


def start_live(manager: SessionManager, source) -> Run:
    manager._stop_run()
    run = Run([], 1.0)
    run.engine = LiveEngine(source)
    run.live = True
    run.source = source
    run.alerts.set_favourites(manager.favourites, manager.only_favourites)
    manager.run = run
    run.task = asyncio.create_task(manager._drive(run))
    manager._notify(urgent=True)
    return run


def register_live_routes(app: FastAPI, manager: SessionManager,
                         source_factory: Optional[Callable[[LiveStartRequest], object]] = None) -> None:
    def default_factory(req: LiveStartRequest):
        if req.recording:
            name = req.recording
            if "/" in name or "\\" in name or ".." in name:
                raise HTTPException(422, "recording must be a plain file name")
            path = RECORDINGS_DIR / name
            if not path.exists():
                raise HTTPException(404, f"no such recording: {name}")
            return RecordedSource(path, parse_speed(req.speed))
        return LiveSource(record=req.record)

    factory = source_factory or default_factory

    @app.post("/api/live/start")
    async def live_start(req: LiveStartRequest = LiveStartRequest()):
        start_live(manager, factory(req))
        return {"ok": True, "mode": "recording" if req.recording else "live"}

    @app.post("/api/live/stop")
    async def live_stop():
        manager._stop_run()
        if manager.run is not None and getattr(manager.run, "live", False):
            manager.run = None  # back to the empty panel, ready for a replay
        manager._notify(urgent=True)
        return {"ok": True}

    @app.get("/api/live/recordings")
    def live_recordings():
        if not RECORDINGS_DIR.exists():
            return []
        return sorted(p.name for p in RECORDINGS_DIR.glob("*.jsonl"))

    @app.get("/api/live/status")
    def live_status():
        run = manager.run
        src = getattr(run, "source", None) if run else None
        if src is None:
            return {"live": False}
        return {"live": True, "connection": src.status, **src.stats}
