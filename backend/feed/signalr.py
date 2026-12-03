"""Transport for the official F1 live timing feed (ASP.NET Core SignalR, JSON protocol, WebSockets).

Protocol (verified against the real endpoint, free topics need no authentication):

1. POST https://livetiming.formula1.com/signalrcore/negotiate?negotiateVersion=1
   -> {"connectionToken": ..., "availableTransports": [...]}  (+ AWSALB load balancer cookies)
2. wss://livetiming.formula1.com/signalrcore?id=<connectionToken>   (send the cookies back)
3. send  {"protocol":"json","version":1}\\x1e   -> server answers {}\\x1e
4. send  {"type":1,"invocationId":"1","target":"Subscribe","arguments":[[topics]]}\\x1e
   -> {"type":3,"invocationId":"1","result":{<topic>: <full current state>, ...}}\\x1e   (snapshot)
5. afterwards {"type":1,"target":"feed","arguments":[<topic>, <partial delta>, <utc timestamp>]}\\x1e
   Every frame is JSON terminated by the record separator 0x1E; type 6 is a ping (keepalive).

The legacy ASP.NET endpoint /signalr/negotiate answers 401 (Basic/Bearer) today, so it is not used.
Topics whose name ends in ".z" carry base64(raw deflate(json)) strings.
"""
from __future__ import annotations

import asyncio
import base64
import copy
import json
import logging
import zlib
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Callable, Dict, Iterable, List, Optional

import httpx

log = logging.getLogger(__name__)

BASE_URL = "https://livetiming.formula1.com/signalrcore"
RS = "\x1e"
USER_AGENT = "BestHTTP"  # what the official clients send; the server is picky about empty agents

# Free public topics. CarData.z / Position.z need an F1 TV subscription since 2025 and are NOT used.
DEFAULT_TOPICS = (
    "Heartbeat", "TimingData", "TimingAppData", "TimingStats", "DriverList", "RaceControlMessages",
    "TrackStatus", "SessionInfo", "SessionStatus", "LapCount", "WeatherData", "ExtrapolatedClock",
    "TopThree", "PitLaneTimeCollection", "PitStopSeries",
)


class LiveAuthError(Exception):
    """The server rejected us with 401/403 (do not retry blindly)."""


@dataclass
class RawMessage:
    """One decoded unit coming off the wire (or out of a recording).

    kind: "snapshot" (data = {topic: full state}), "feed" (topic + partial delta) or
    "status" (data = human-readable connection note, never recorded).
    """
    kind: str
    topic: Optional[str] = None
    data: Any = None
    ts: Optional[datetime] = None  # timestamp carried by the feed (UTC), if any
    wall: Optional[datetime] = None  # when we received it


# ---------------------------------------------------------------------------- pure helpers
def inflate_z(payload: str) -> Any:
    """Decode a ".z" topic payload: base64 -> raw deflate -> JSON."""
    raw = zlib.decompress(base64.b64decode(payload), -zlib.MAX_WBITS)
    return json.loads(raw.decode("utf-8-sig"))


def parse_ts(s: Any) -> Optional[datetime]:
    """'2026-11-29T17:27:34.1234567Z' (7 fractional digits) or without Z -> aware UTC datetime."""
    if not isinstance(s, str) or not s:
        return None
    s = s.strip().rstrip("Z")
    if "." in s:
        head, frac = s.split(".", 1)
        s = f"{head}.{frac[:6]}"
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        return None
    return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)


def indexed(x: Any) -> List[Any]:
    """Feed 'lists' arrive as real lists in snapshots but as {"0": ..., "1": ...} dicts in deltas."""
    if isinstance(x, list):
        return x
    if isinstance(x, dict):
        return [v for _, v in sorted(((int(k), v) for k, v in x.items() if str(k).isdigit()))]
    return []


def merge_delta(target: Any, delta: Any) -> Any:
    """Deep-merge a partial `delta` into `target` and return the result.

    - dict into dict: recursive; "_deleted": [keys] removes keys; "_kf" markers are kept as plain data.
    - dict with digit keys into a list: updates elements by index (list grows if needed).
    - anything else (scalars, lists): replaces.
    """
    if isinstance(delta, dict):
        if isinstance(target, list):
            for k, v in delta.items():
                if not str(k).isdigit():
                    continue
                i = int(k)
                while len(target) <= i:
                    target.append(None)
                target[i] = merge_delta(target[i], v)
            return target
        if not isinstance(target, dict):
            target = {}
        for k, v in delta.items():
            if k == "_deleted":
                for name in (v if isinstance(v, list) else [v]):
                    target.pop(str(name), None)
            else:
                target[k] = merge_delta(target.get(k), v)
        return target
    return copy.deepcopy(delta)


def decode_topic_data(topic: str, data: Any):
    """Return (clean topic name, decoded data); ".z" topics are inflated."""
    if topic.endswith(".z") and isinstance(data, str):
        return topic[:-2], inflate_z(data)
    return topic, data


def decode_frames(text: str, now: Optional[Callable[[], datetime]] = None) -> List[RawMessage]:
    """Parse one websocket text message (possibly several RS-separated JSON frames).

    Raises ConnectionError for close frames / failed completions so the caller reconnects.
    """
    now = now or (lambda: datetime.now(timezone.utc))
    out: List[RawMessage] = []
    for part in text.split(RS):
        part = part.strip()
        if not part:
            continue
        try:
            f = json.loads(part)
        except ValueError:
            log.warning("undecodable frame: %.80s", part)
            continue
        t = f.get("type")
        if t == 1 and f.get("target") == "feed":
            args = f.get("arguments") or []
            if len(args) < 2:
                continue
            topic, data = decode_topic_data(str(args[0]), args[1])
            out.append(RawMessage("feed", topic, data, parse_ts(args[2]) if len(args) > 2 else None, now()))
        elif t == 3:
            if f.get("error"):
                raise ConnectionError(f"subscribe failed: {f['error']}")
            res = f.get("result")
            if isinstance(res, dict):
                snap: Dict[str, Any] = {}
                for topic, data in res.items():
                    name, dec = decode_topic_data(topic, data)
                    snap[name] = dec
                out.append(RawMessage("snapshot", None, snap, None, now()))
        elif t == 7:
            raise ConnectionError(f"server closed the connection: {f.get('error')}")
        # type 6 (ping) and the {} handshake answer are ignored
    return out


# ---------------------------------------------------------------------------- client
class SignalRCoreClient:
    """Async iterator of RawMessage with automatic reconnection (exponential backoff) and keepalive."""

    def __init__(self, topics: Iterable[str] = DEFAULT_TOPICS, base_url: str = BASE_URL,
                 ping_interval: float = 15.0, idle_timeout: float = 60.0,
                 backoff: Iterable[float] = (1, 2, 4, 8, 15, 30, 60), max_attempts: Optional[int] = None,
                 connect_timeout: float = 20.0) -> None:
        self.topics = list(topics)
        self.base_url = base_url.rstrip("/")
        self.ping_interval = ping_interval
        self.idle_timeout = idle_timeout  # server pings every ~15 s; silence this long => dead socket
        self.backoff = list(backoff)
        self.max_attempts = max_attempts
        self.connect_timeout = connect_timeout

    async def messages(self) -> AsyncIterator[RawMessage]:
        attempt = 0
        while True:
            try:
                async for m in self._session():
                    attempt = 0
                    yield m
                reason = "connection closed"
            except asyncio.CancelledError:
                raise
            except LiveAuthError:
                raise
            except Exception as exc:  # network errors, protocol errors, timeouts
                reason = f"{type(exc).__name__}: {exc}"
            attempt += 1
            if self.max_attempts is not None and attempt > self.max_attempts:
                raise ConnectionError(f"giving up after {self.max_attempts} attempts ({reason})")
            delay = self.backoff[min(attempt - 1, len(self.backoff) - 1)]
            log.warning("live feed lost (%s); reconnecting in %ss", reason, delay)
            yield RawMessage("status", data=f"reconnecting in {delay}s ({reason})",
                             wall=datetime.now(timezone.utc))
            await asyncio.sleep(delay)

    async def _negotiate(self):
        headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip, identity"}
        async with httpx.AsyncClient(headers=headers, timeout=self.connect_timeout) as c:
            r = await c.post(f"{self.base_url}/negotiate", params={"negotiateVersion": 1})
            if r.status_code in (401, 403):
                raise LiveAuthError(f"negotiate answered HTTP {r.status_code}")
            r.raise_for_status()
            info = r.json()
            cookie = "; ".join(f"{k}={v}" for k, v in c.cookies.items())
        token = info.get("connectionToken") or info.get("connectionId")
        if not token:
            raise ConnectionError(f"negotiate gave no token: {info}")
        return token, cookie

    async def _session(self) -> AsyncIterator[RawMessage]:
        import websockets  # imported lazily so the module imports without the dependency

        token, cookie = await self._negotiate()
        url = self.base_url.replace("https://", "wss://", 1).replace("http://", "ws://", 1) + f"?id={token}"
        headers = {"User-Agent": USER_AGENT}
        if cookie:
            headers["Cookie"] = cookie
        async with websockets.connect(url, additional_headers=headers, max_size=None,
                                      open_timeout=self.connect_timeout, ping_interval=None) as ws:
            await ws.send(json.dumps({"protocol": "json", "version": 1}) + RS)
            hs = await asyncio.wait_for(ws.recv(), self.connect_timeout)
            if '"error"' in str(hs):
                raise ConnectionError(f"handshake rejected: {hs}")
            await ws.send(json.dumps({"type": 1, "invocationId": "1", "target": "Subscribe",
                                      "arguments": [self.topics]}) + RS)
            log.info("live feed connected, subscribed to %d topics", len(self.topics))
            pinger = asyncio.create_task(self._ping_loop(ws))
            try:
                while True:
                    text = await asyncio.wait_for(ws.recv(), self.idle_timeout)
                    if isinstance(text, bytes):
                        text = text.decode("utf-8")
                    for m in decode_frames(text):
                        yield m
            finally:
                pinger.cancel()

    async def _ping_loop(self, ws) -> None:
        try:
            while True:
                await asyncio.sleep(self.ping_interval)
                await ws.send(json.dumps({"type": 6}) + RS)
        except Exception:
            pass  # the receive loop notices a dead socket
