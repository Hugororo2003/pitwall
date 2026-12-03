"""One-replay-at-a-time session manager.

A Run owns a RaceState and a ReplayEngine. A background asyncio task applies events to the state.
A publisher task broadcasts JSON snapshots to WebSocket clients: at most every SNAPSHOT_INTERVAL
seconds, and immediately for race-control messages, track-status changes and control actions.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import time
from dataclasses import asdict, is_dataclass
from datetime import datetime, timedelta
from typing import Any, Callable, Optional, Sequence, Set

from fastapi import WebSocket

from ..alerts.engine import RC_CATEGORY_ES, RC_FLAG_ES, AlertEngine, rc_text_es
from ..feed import events as ev
from ..feed.replay import ReplayEngine
from ..state.race_state import RaceState

log = logging.getLogger(__name__)

SNAPSHOT_INTERVAL = 0.25  # seconds, so at most 4 snapshots per second
RC_TAIL = 30
ALERT_TAIL = 60  # recent alerts included in every snapshot
YIELD_EVERY = 200  # apply this many events between event-loop yields


class SessionError(Exception):
    """A control action was requested but no replay has been started."""


def jsonable(v: Any) -> Any:
    """Recursively convert to JSON-safe values: datetime -> ISO, timedelta -> seconds, dataclass -> dict."""
    if isinstance(v, datetime):
        return v.isoformat()
    if isinstance(v, timedelta):
        return v.total_seconds()
    if isinstance(v, float) and not math.isfinite(v):
        return None
    if isinstance(v, dict):
        return {str(k): jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [jsonable(x) for x in v]
    if is_dataclass(v) and not isinstance(v, type):
        return jsonable(asdict(v))
    return v


class Run:
    """One replay: its events, the pacing engine, and the state built from them."""

    def __init__(self, events: Sequence[ev.FeedEvent], speed: float, start_offset: float = 0.0,
                 total_laps: Optional[int] = None, paused: bool = False,
                 alerts: Optional[AlertEngine] = None, mute_until: Optional[datetime] = None) -> None:
        self.events = list(events)
        self.speed = speed
        self.start_offset = start_offset
        self.state = RaceState()
        if total_laps:
            self.state.total_laps = total_laps
        self.engine = ReplayEngine(self.events, speed, start_offset)
        # `alerts` carries history/favourites across a speed change; events up to `mute_until` were
        # already alerted on, so they are re-evaluated silently while the state is rebuilt.
        self.alerts = alerts or AlertEngine()
        self.mute_until = mute_until
        self.anchor: Optional[datetime] = self.engine.race_start() or (
            self.events[0].ts if self.events else None)
        self.meeting = next((e.meeting_name for e in self.events if isinstance(e, ev.SessionInfoEvent)), "")
        self.finished = False
        self.error: Optional[str] = None
        self.paused = False
        self.gate = asyncio.Event()  # set means running
        self.gate.set()
        self.task: Optional[asyncio.Task] = None
        if paused:
            self.pause()

    def pause(self) -> None:
        self.paused = True
        self.gate.clear()
        self.engine.pause()

    def resume(self) -> None:
        self.paused = False
        self.gate.set()
        self.engine.resume()

    def apply(self, e: ev.FeedEvent) -> list:
        """Feed one event through state and alerts; returns the alerts it raised. Shared with the
        offline demo exporter so both run the exact same pipeline."""
        self.state.apply(e)
        muted = self.mute_until is not None and e.ts <= self.mute_until
        try:
            return self.alerts.process(self.state, e, quiet=muted)
        except Exception:  # an alert bug must never stop the replay
            log.exception("alert engine failed")
            return []

    def offset(self) -> float:
        """Seconds of race time replayed so far (clamped at 0 during the pre-race setup)."""
        if self.anchor is None or self.state.clock is None:
            return 0.0
        return max(0.0, (self.state.clock - self.anchor).total_seconds())


def rc_dict(e) -> dict:
    """Race-control entry for the web: raw FIA text plus Spanish text/labels when a rule applies."""
    return {"ts": e.ts, "lap": e.lap, "category": e.category, "flag": e.flag, "message": e.message,
            "message_es": rc_text_es(e), "category_es": RC_CATEGORY_ES.get(e.category),
            "flag_es": RC_FLAG_ES.get((e.flag or "").upper())}


def build_snapshot(run: Optional[Run]) -> dict:
    """The dict the WebSocket sends (before jsonable())."""
    if run is None:
        return {"session": None, "tower": [], "race_control": [],
                "alerts": [],
                "replay": {"speed": None, "paused": False, "offset_seconds": 0.0,
                           "finished": False, "error": None}}
    st = run.state
    tower = st.tower()
    for row in tower:  # tower() has no colour; add it for the team colour bar
        c = st.drivers[row["no"]].team_colour
        row["colour"] = f"#{c}" if c else None
    st_alerts = list(run.alerts.history)[-ALERT_TAIL:]
    rc = [rc_dict(e) for e in st.race_control[-RC_TAIL:]]
    return {
        "session": {
            "name": ((run.meeting or st.circuit) or "") + (" · finalizada" if run.finished else "") or None,
            "finished": run.finished, "country": st.country, "year": st.year,
            "lap": st.lap_count, "total_laps": st.total_laps, "track_status": st.track_status,
            "weather": st.weather,
        },
        "tower": tower,
        "race_control": rc,
        "alerts": list(st_alerts),
        "replay": {
            "speed": "max" if math.isinf(run.speed) else run.speed, "paused": run.paused,
            "offset_seconds": round(run.offset(), 1), "finished": run.finished, "error": run.error,
        },
    }


class SessionManager:
    def __init__(self, loader: Callable[[Any], Sequence[ev.FeedEvent]]) -> None:
        self.loader = loader
        self.run: Optional[Run] = None
        self.clients: Set[WebSocket] = set()
        self._wake = asyncio.Event()
        self._urgent = False
        self._last_sent = 0.0
        self._publisher: Optional[asyncio.Task] = None
        self.favourites: Set[int] = set()
        self.only_favourites = False

    # ------------------------------------------------------------ lifecycle
    def start_publisher(self) -> None:
        self._publisher = asyncio.create_task(self._publish_loop())

    async def shutdown(self) -> None:
        self._stop_run()
        if self._publisher:
            self._publisher.cancel()

    def _stop_run(self) -> None:
        if self.run and self.run.task and not self.run.task.done():
            self.run.task.cancel()

    # -------------------------------------------------------------- control
    def start(self, events: Sequence[ev.FeedEvent], speed: float, start_offset: float = 0.0,
              total_laps: Optional[int] = None) -> None:
        self._stop_run()
        self.run = Run(events, speed, start_offset, total_laps)
        self.run.alerts.set_favourites(self.favourites, self.only_favourites)
        self.run.task = asyncio.create_task(self._drive(self.run))
        self._notify(urgent=True)

    def pause(self) -> None:
        run = self._require_run()
        if not run.paused and not run.finished:
            run.pause()
        self._notify(urgent=True)

    def resume(self) -> None:
        run = self._require_run()
        if run.paused:
            run.resume()
        self._notify(urgent=True)

    def set_speed(self, speed: float) -> None:
        """Changing pace restarts the replay at the current race offset. The state is rebuilt by
        fast-forwarding the events before that point, so pacing is never re-anchored mid-stream."""
        run = self._require_run()
        offset = run.offset()
        self._stop_run()
        carried = AlertEngine(favourites=self.favourites, only_favourites=self.only_favourites,
                              first_id=run.alerts._next_id)
        carried.history.extend(run.alerts.history)
        self.run = Run(run.events, speed, start_offset=offset, total_laps=run.state.total_laps,
                       paused=run.paused, alerts=carried, mute_until=run.state.clock)
        self.run.task = asyncio.create_task(self._drive(self.run))
        self._notify(urgent=True)

    def set_favourites(self, drivers, only=None) -> None:
        """Driver numbers the alert engine should prioritise (and filter to, if it was told to)."""
        self.favourites = {int(x) for x in drivers}
        if only is not None:
            self.only_favourites = only
        if self.run:
            self.run.alerts.set_favourites(self.favourites, self.only_favourites)

    def _require_run(self) -> Run:
        if self.run is None:
            raise SessionError("no replay running")
        return self.run

    # ------------------------------------------------------------ the driver
    async def _drive(self, run: Run) -> None:
        n = 0
        try:
            async for e in run.engine:
                if not run.gate.is_set():  # manager-level pause also covers fast-forward events
                    await run.gate.wait()
                new_alerts = run.apply(e)
                n += 1
                urgent = bool(new_alerts) or isinstance(e, (ev.RaceControlMessage, ev.TrackStatusUpdate))
                self._notify(urgent=urgent)
                if n % YIELD_EVERY == 0:
                    await asyncio.sleep(0)
            run.finished = True
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # keep the server alive and surface the error in the snapshot
            log.exception("replay failed")
            run.error = f"{type(exc).__name__}: {exc}"
        self._notify(urgent=True)

    # ------------------------------------------------------------ snapshots
    def snapshot(self) -> dict:
        return build_snapshot(self.run)

    def snapshot_json(self) -> str:
        return json.dumps(jsonable(self.snapshot()), allow_nan=False)

    def _notify(self, urgent: bool = False) -> None:
        if urgent:
            self._urgent = True
        self._wake.set()

    async def _publish_loop(self) -> None:
        while True:
            await self._wake.wait()
            self._wake.clear()
            if not self._urgent:
                delay = SNAPSHOT_INTERVAL - (time.monotonic() - self._last_sent)
                if delay > 0:
                    await asyncio.sleep(delay)
            self._urgent = False
            self._last_sent = time.monotonic()
            await self.broadcast()

    async def broadcast(self) -> None:
        text = self.snapshot_json()
        for ws in list(self.clients):
            try:
                await ws.send_text(text)
            except Exception:
                self.clients.discard(ws)
