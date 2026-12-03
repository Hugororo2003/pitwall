"""Replay engine + OpenF1 historical feed source."""
from __future__ import annotations

import asyncio
import time
from datetime import datetime, timedelta
from typing import AsyncIterator, Optional, Sequence

from . import events as ev
from .convert import convert_session
from .openf1 import OpenF1Client


def parse_speed(s) -> float:
    """'1', '10x', 'max' -> float (inf for max)."""
    if isinstance(s, (int, float)):
        return float(s)
    s = str(s).lower()
    if s in ("max", "inf"):
        return float("inf")
    return float(s[:-1] if s.endswith("x") else s)


class ReplayEngine:
    """Paces a time-ordered list of events at `speed` x real time.

    - speed=inf ("max") emits as fast as the consumer pulls.
    - Events before the race start (first LapStarted) minus `lead_in` seconds are emitted immediately
      (setup data: drivers, weather, grid) so replays do not idle for the pre-race hour.
    - start_offset (seconds after race start) seeks: earlier events are emitted immediately to build state.
    - pause()/resume() freeze the playback clock.
    """

    def __init__(self, events: Sequence[ev.FeedEvent], speed: float = 1.0, start_offset: float = 0.0,
                 lead_in: float = 30.0) -> None:
        self.events = list(events)
        self.speed = speed
        self.start_offset = start_offset
        self.lead_in = lead_in
        self._running = asyncio.Event()
        self._running.set()

    def race_start(self) -> Optional[datetime]:
        for e in self.events:
            if isinstance(e, ev.LapStarted):
                return e.ts
        return None

    def pause(self) -> None:
        self._running.clear()

    def resume(self) -> None:
        self._running.set()

    async def __aiter__(self) -> AsyncIterator[ev.FeedEvent]:
        rs = self.race_start()
        if rs is None:
            cutoff = self.events[0].ts if self.events else None
        else:
            cutoff = rs + timedelta(seconds=self.start_offset)
            if self.start_offset <= 0:
                cutoff = rs - timedelta(seconds=self.lead_in)
        paced = self.speed != float("inf")
        wall0 = media0 = None
        n = 0
        for e in self.events:
            if cutoff is not None and e.ts <= cutoff:
                yield e  # fast-forward region
                n += 1
                if n % 2000 == 0:
                    await asyncio.sleep(0)
                continue
            if paced:
                if media0 is None:
                    media0, wall0 = e.ts, time.monotonic()
                while True:
                    await self._running.wait()
                    due = wall0 + (e.ts - media0).total_seconds() / self.speed
                    delay = due - time.monotonic()
                    if delay <= 0:
                        break
                    await asyncio.sleep(min(delay, 0.25))
                    if not self._running.is_set():  # paused mid-wait: shift the clock
                        t = time.monotonic()
                        await self._running.wait()
                        wall0 += time.monotonic() - t
            else:
                await self._running.wait()
            yield e
            n += 1
            if not paced and n % 2000 == 0:
                await asyncio.sleep(0)


class OpenF1ReplaySource:
    """FeedSource that replays a past OpenF1 session (2023+)."""

    def __init__(self, session_key: Optional[int] = None, *, year: Optional[int] = None,
                 country: Optional[str] = None, meeting: Optional[str] = None,
                 session_name: str = "Race", speed=1.0, start_offset: float = 0.0,
                 client: Optional[OpenF1Client] = None) -> None:
        self.client = client or OpenF1Client()
        self.speed = parse_speed(speed)
        self.start_offset = start_offset
        if session_key is None:
            if year is None:
                raise ValueError("Give session_key or year + country/meeting")
            self.session = self.client.find_session(year, session_name, country, meeting)
        else:
            self.session = {"session_key": session_key}
        self._events: Optional[list] = None
        self.engine: Optional[ReplayEngine] = None

    def load(self) -> list:
        if self._events is None:
            key = self.session["session_key"]
            data = self.client.fetch_session(key)
            if "date_start" not in self.session:  # only the key was given: look it up
                self.session = self.client._get("sessions", {"session_key": key})[0]
            self._events = convert_session(self.session, data)
        return self._events

    async def events(self) -> AsyncIterator[ev.FeedEvent]:
        self.engine = ReplayEngine(self.load(), self.speed, self.start_offset)
        async for e in self.engine:
            yield e
