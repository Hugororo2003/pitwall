"""OpenF1 REST client with throttling and on-disk caching (<datos>/cache/openf1/; en dev data/cache/openf1/)."""
from __future__ import annotations

import json
import time
from collections import deque
from pathlib import Path
from typing import Optional

import httpx

from ..paths import cache_dir
from ..version import __version__

BASE_URL = "https://api.openf1.org/v1"
DEFAULT_CACHE_DIR = cache_dir()

ENDPOINTS = ("drivers", "laps", "stints", "pit", "position", "intervals", "race_control", "weather")
# Bulky fields we never use; dropped before caching.
_DROP = {"laps": ("segments_sector_1", "segments_sector_2", "segments_sector_3")}


LIVE_LOCK_MESSAGE = (
    "Hay una sesión de F1 en directo y OpenF1 bloquea las repeticiones hasta que termine. "
    "Las carreras que ya hayas visto antes siguen funcionando y el modo Directo sí funciona. "
    "Vuelve a probar cuando acabe la sesión."
)


class OpenF1LiveLock(RuntimeError):
    """OpenF1 refuses unauthenticated requests while a session is live."""

    def __init__(self, message: str = LIVE_LOCK_MESSAGE) -> None:
        super().__init__(message)


class Throttle:
    """Sliding window: at most `per_second` req/s and `per_minute` req/min."""

    def __init__(self, per_second: float = 2.5, per_minute: int = 25) -> None:
        self.min_gap = 1.0 / per_second
        self.per_minute = per_minute
        self._times: deque = deque()

    def wait(self) -> None:
        now = time.monotonic()
        while self._times and now - self._times[0] > 60:
            self._times.popleft()
        delay = 0.0
        if self._times:
            delay = max(delay, self.min_gap - (now - self._times[-1]))
        if len(self._times) >= self.per_minute:
            delay = max(delay, 60 - (now - self._times[0]) + 0.1)
        if delay > 0:
            time.sleep(delay)
        self._times.append(time.monotonic())


class OpenF1Client:
    def __init__(self, cache_dir: Optional[Path] = None, throttle: Optional[Throttle] = None,
                 http: Optional[httpx.Client] = None) -> None:
        self.cache_dir = Path(cache_dir) if cache_dir else DEFAULT_CACHE_DIR
        self.throttle = throttle or Throttle()
        self._http = http or httpx.Client(timeout=60, headers={"User-Agent": f"pitwall/{__version__}"})

    def _get(self, endpoint: str, params: dict) -> list:
        for attempt in range(5):
            self.throttle.wait()
            r = self._http.get(f"{BASE_URL}/{endpoint}", params=params)
            if r.status_code == 429:
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code in (401, 403):
                raise OpenF1LiveLock()
            r.raise_for_status()
            return r.json()
        raise RuntimeError(f"OpenF1 rate limited too long on {endpoint}")

    def session_info(self, session_key: int) -> dict:
        """Session row for a key, from cache when possible (no HTTP for known sessions)."""
        d = self.cache_dir / "openf1" / str(session_key)
        f = d / "session.json"
        if f.exists():
            return json.loads(f.read_text(encoding="utf-8"))
        row = None
        for lst in sorted((self.cache_dir / "openf1").glob("sessions_*.json")):
            try:
                rows = json.loads(lst.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            row = next((s for s in rows if str(s.get("session_key")) == str(session_key)), None)
            if row:
                break
        if row is None:
            row = self._get("sessions", {"session_key": session_key})[0]
        d.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(row), encoding="utf-8")
        return row

    def find_session(self, year: int, session_name: str = "Race", country: Optional[str] = None,
                     meeting: Optional[str] = None) -> dict:
        """Look up a session by year + session name + (country or meeting/location substring)."""
        key = f"sessions_{year}_{session_name}.json".replace(" ", "_")
        path = self.cache_dir / "openf1" / key
        if path.exists():
            sessions = json.loads(path.read_text(encoding="utf-8"))
        else:
            sessions = self._get("sessions", {"year": year, "session_name": session_name})
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(sessions), encoding="utf-8")
        needle = (country or meeting or "").lower()
        hits = [s for s in sessions if not s.get("is_cancelled") and (
            not needle or needle in (s.get("country_name") or "").lower()
            or needle in (s.get("location") or "").lower()
            or needle in (s.get("circuit_short_name") or "").lower())]
        if not hits:
            raise LookupError(f"No {year} {session_name} session matching {needle!r}")
        return hits[0]

    def fetch_session(self, session_key: int) -> dict:
        """All endpoints for a session, downloaded once and cached per endpoint."""
        out: dict = {}
        d = self.cache_dir / "openf1" / str(session_key)
        d.mkdir(parents=True, exist_ok=True)
        for ep in ENDPOINTS:
            f = d / f"{ep}.json"
            if f.exists():
                out[ep] = json.loads(f.read_text(encoding="utf-8"))
                continue
            rows = self._get(ep, {"session_key": session_key})
            for k in _DROP.get(ep, ()):
                for r in rows:
                    r.pop(k, None)
            f.write_text(json.dumps(rows), encoding="utf-8")
            out[ep] = rows
        return out
