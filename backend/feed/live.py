"""Live F1 timing feed source (official SignalR feed, free public topics only).

LiveSource turns any stream of RawMessage (the real SignalR client, or a recorded session) into the
normalized FeedEvents of events.py, so RaceState and the strategy code are source-agnostic.

Recording: LiveSource(record=True) writes every raw message to <datos>/live_recordings/<timestamp>.jsonl (dev: data/live_recordings/);
RecordingMessages(path) replays such a file through the very same converter (offline testing).
Recording format, one JSON object per line:
  {"t": "<wall clock ISO>", "kind": "snapshot", "data": {topic: full state}}
  {"t": "...", "kind": "feed", "topic": "TimingData", "data": {...delta...}, "ts": "<feed utc ISO>"}
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncIterator, Optional, Union

from .events import FeedEvent
from .livetiming_convert import LiveTimingConverter
from .signalr import DEFAULT_TOPICS, RawMessage, SignalRCoreClient, parse_ts

from ..paths import recordings_dir

log = logging.getLogger(__name__)

RECORDINGS_DIR = recordings_dir()


def new_recording_path(directory: Path = RECORDINGS_DIR) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    return directory / (datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + ".jsonl")


class Recorder:
    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path) if path else new_recording_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._f = open(self.path, "a", encoding="utf-8")

    def write(self, m: RawMessage) -> None:
        if m.kind not in ("snapshot", "feed"):
            return
        rec = {"t": (m.wall or datetime.now(timezone.utc)).isoformat(), "kind": m.kind}
        if m.topic:
            rec["topic"] = m.topic
        rec["data"] = m.data
        if m.ts:
            rec["ts"] = m.ts.isoformat()
        self._f.write(json.dumps(rec, separators=(",", ":")) + "\n")
        self._f.flush()

    def close(self) -> None:
        self._f.close()


class RecordingMessages:
    """Async iterator over a .jsonl recording. speed: 1/10/'max' x the original wall-clock pacing."""

    def __init__(self, path: Union[str, Path], speed: float = float("inf")) -> None:
        self.path = Path(path)
        self.speed = speed

    async def messages(self) -> AsyncIterator[RawMessage]:
        wall0 = media0 = None
        n = 0
        with open(self.path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                r = json.loads(line)
                wall = parse_ts(r.get("t"))
                if self.speed != float("inf") and wall is not None:
                    if media0 is None:
                        media0, wall0 = wall, time.monotonic()
                    delay = wall0 + (wall - media0).total_seconds() / self.speed - time.monotonic()
                    if delay > 0:
                        await asyncio.sleep(delay)
                yield RawMessage(r["kind"], r.get("topic"), r.get("data"), parse_ts(r.get("ts")), wall)
                n += 1
                if n % 500 == 0:
                    await asyncio.sleep(0)


class LiveSource:
    """FeedSource over the official live feed.

    `messages`: any object with an async `messages()` iterator (defaults to a SignalRCoreClient).
    `record`: True (auto path), a Path, or False/None.
    """

    def __init__(self, messages=None, record: Union[bool, str, Path, None] = False,
                 topics=DEFAULT_TOPICS) -> None:
        self._messages = messages if messages is not None else SignalRCoreClient(topics)
        self.converter = LiveTimingConverter()
        self.recorder = Recorder(None if record is True else record) if record else None
        self.status = "idle"  # last connection note, shown by the CLI/server
        self.stats = {"messages": 0, "events": 0}

    async def events(self) -> AsyncIterator[FeedEvent]:
        try:
            async for m in self._messages.messages():
                if m.kind == "status":
                    self.status = str(m.data)
                    continue
                self.status = "connected"
                if self.recorder:
                    self.recorder.write(m)
                self.stats["messages"] += 1
                for e in self.converter.handle(m):
                    self.stats["events"] += 1
                    yield e
        finally:
            if self.recorder:
                self.recorder.close()


def RecordedSource(path: Union[str, Path], speed: float = float("inf")) -> LiveSource:
    """A LiveSource fed from a recording instead of the network."""
    return LiveSource(messages=RecordingMessages(path, speed))

F1LiveSignalRSource = LiveSource  # backwards-compatible name from the original stub
