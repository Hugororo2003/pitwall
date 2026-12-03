"""Convert the merged official live-timing topics into the project's normalized FeedEvents.

LiveTimingConverter keeps one merged JSON document per topic (snapshot + deltas) and, after every
update, diffs it against what was already emitted, so applying the same data twice (for example the
snapshot after a reconnect) never produces duplicate events.

Mapping (topic -> events):
  SessionInfo + LapCount.TotalLaps -> SessionInfoEvent        DriverList -> DriverInfo
  TimingData: Position -> PositionUpdate; GapToLeader/IntervalToPositionAhead -> IntervalUpdate;
              NumberOfLaps increments -> LapCompleted + LapStarted; InPit edges -> PitStop
  TimingAppData.Stints -> StintUpdate                         TrackStatus -> TrackStatusUpdate
  RaceControlMessages -> RaceControlMessage                   WeatherData -> WeatherUpdate

Pit semantics follow the replay source: the lap during which InPit turned true is the pit-in lap; the
next lap is the pit-out lap; PitStop is emitted when InPit turns false again (pit exit).
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from . import events as ev
from .signalr import RawMessage, indexed, merge_delta, parse_ts

TRACK_STATUS = {"1": "GREEN", "2": "YELLOW", "3": "YELLOW", "4": "SC", "5": "RED", "6": "VSC", "7": "VSC"}
STARTED = {"Started", "Aborted", "Suspended", "Finished", "Finalised", "Ends"}
FINISHED = {"Finished", "Finalised", "Ends"}
PENDING_TIMEOUT = 10.0  # seconds to wait for LastLapTime after NumberOfLaps increments
ORDER = ("SessionInfo", "DriverList", "SessionStatus", "LapCount", "TrackStatus", "WeatherData",
         "TimingAppData", "TimingData", "RaceControlMessages")


def parse_lap_time(v: Any) -> Optional[float]:
    """'1:27.741' -> 87.741, '27.741' -> 27.741, ''/None -> None."""
    if not isinstance(v, str) or not v.strip():
        return None
    m = re.fullmatch(r"\s*(?:(\d+):)?(\d+(?:\.\d+)?)\s*", v)
    if not m:
        return None
    return (int(m.group(1)) * 60 if m.group(1) else 0) + float(m.group(2))


def parse_gap(v: Any):
    """'+31.476' -> 31.476 | '1L'/'1 LAP'/'+1 LAP' -> '+1 LAP' | ''/None -> None | other text unchanged."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if not s:
        return None
    m = re.fullmatch(r"\+?\s*(\d+)\s*(?:L|LAPS?)", s, re.I)
    if m:
        return f"+{int(m.group(1))} LAP"
    try:
        return float(s.lstrip("+"))
    except ValueError:
        return s  # e.g. "LAP 57", "STOPPED", "NO TIME"


def _int(v: Any) -> Optional[int]:
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def _float(v: Any) -> Optional[float]:
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return None


class _Driver:
    """Per-driver memory of what has been emitted."""

    def __init__(self) -> None:
        self.position: Optional[int] = None
        self.gaps: Any = "unset"
        self.laps: Optional[int] = None  # NumberOfLaps baseline; None until the first LapStarted
        self.in_pit = False
        self.pit_in_lap = False  # InPit seen during the current lap
        self.out_lap = False  # current lap is a pit-out lap
        self.pit_enter_ts: Optional[datetime] = None
        self.pit_lap = 0
        self.sectors: List[Optional[float]] = [None, None, None]
        self.stints: Dict[int, tuple] = {}
        self.seen_lt: Any = None  # last LastLapTime value seen
        self.lt_fresh = False  # LastLapTime changed since the last lap was emitted
        self.pending: Optional[dict] = None  # lap whose NumberOfLaps arrived but not its time yet


class LiveTimingConverter:
    def __init__(self) -> None:
        self.m: Dict[str, Any] = {}  # merged state per topic
        self.drivers: Dict[int, _Driver] = {}
        self._session_sig: Any = None
        self._driver_sigs: Dict[int, tuple] = {}
        self._track: Optional[str] = None
        self._weather: Any = None
        self._rc_sent = 0
        self.last_ts: Optional[datetime] = None

    # --------------------------------------------------------------- public
    def handle(self, msg: RawMessage) -> List[ev.FeedEvent]:
        if msg.kind == "status":
            return []
        ts = msg.ts or msg.wall or datetime.now(timezone.utc)
        if msg.kind == "snapshot":
            topics = dict(msg.data or {})
            hb = parse_ts((topics.get("Heartbeat") or {}).get("Utc"))
            if msg.ts is None and hb is not None:
                ts = hb
            for t, d in topics.items():
                self.m[t] = merge_delta(None, d)
            changed = list(topics)
        elif msg.kind == "feed" and msg.topic:
            self.m[msg.topic] = merge_delta(self.m.get(msg.topic), msg.data)
            changed = [msg.topic]
        else:
            return []
        self.last_ts = ts
        return self._process(changed, ts)

    # -------------------------------------------------------------- internals
    def _process(self, changed: List[str], ts: datetime) -> List[ev.FeedEvent]:
        out: List[ev.FeedEvent] = []
        for num, d in self.drivers.items():
            if d.pending and (ts - d.pending["ts"]).total_seconds() > PENDING_TIMEOUT:
                self._flush_lap(num, d, out)  # fallback: emit with whatever LastLapTime holds
        todo = set(changed)
        if "SessionStatus" in todo:  # laps start when the session starts: needs TimingData pass
            todo.add("TimingData")
        for topic in ORDER:
            if topic in todo:
                getattr(self, "_on_" + topic)(ts, out)
        return out

    def _started(self) -> bool:
        return (self.m.get("SessionStatus") or {}).get("Status") in STARTED

    def _finished(self) -> bool:
        return (self.m.get("SessionStatus") or {}).get("Status") in FINISHED

    def _on_SessionInfo(self, ts, out) -> None:
        si = self.m.get("SessionInfo") or {}
        meeting = si.get("Meeting") or {}
        start = parse_ts(si.get("StartDate"))
        sig = (si.get("Key"), meeting.get("Name"), (meeting.get("Country") or {}).get("Name"),
               (meeting.get("Circuit") or {}).get("ShortName"), si.get("Name"),
               _int((self.m.get("LapCount") or {}).get("TotalLaps")))
        if sig == self._session_sig or not si:
            return
        self._session_sig = sig
        out.append(ev.SessionInfoEvent(
            ts=ts, session_key=_int(si.get("Key")), meeting_name=meeting.get("Name") or "",
            country=sig[2] or "", circuit=sig[3] or "", session_name=si.get("Name") or "",
            year=start.year if start else ts.year, total_laps=sig[5]))

    def _on_LapCount(self, ts, out) -> None:
        self._on_SessionInfo(ts, out)

    def _on_DriverList(self, ts, out) -> None:
        for key, d in (self.m.get("DriverList") or {}).items():
            if not isinstance(d, dict) or key == "_kf":
                continue
            num = _int(d.get("RacingNumber") or key)
            if num is None:
                continue
            sig = (d.get("Tla"), d.get("FullName") or d.get("BroadcastName"), d.get("TeamName"),
                   d.get("TeamColour"))
            if self._driver_sigs.get(num) == sig:
                continue
            self._driver_sigs[num] = sig
            out.append(ev.DriverInfo(ts=ts, number=num, code=sig[0] or "", name=sig[1] or "",
                                     team=sig[2] or "", team_colour=(sig[3] or "").lstrip("#")))

    def _on_SessionStatus(self, ts, out) -> None:
        pass  # handled through TimingData pass (lap 1 start)

    def _on_TrackStatus(self, ts, out) -> None:
        code = str((self.m.get("TrackStatus") or {}).get("Status", "")).strip()
        status = TRACK_STATUS.get(code)
        if status and status != self._track:
            self._track = status
            out.append(ev.TrackStatusUpdate(ts=ts, status=status))

    def _on_WeatherData(self, ts, out) -> None:
        w = self.m.get("WeatherData") or {}
        sig = tuple(w.get(k) for k in ("AirTemp", "TrackTemp", "Humidity", "Pressure", "Rainfall",
                                       "WindSpeed", "WindDirection"))
        if sig == self._weather or not any(sig):
            return
        self._weather = sig
        out.append(ev.WeatherUpdate(
            ts=ts, air_temp=_float(sig[0]), track_temp=_float(sig[1]), humidity=_float(sig[2]),
            pressure=_float(sig[3]), rainfall=(_float(sig[4]) or 0) > 0, wind_speed=_float(sig[5]),
            wind_direction=_int(sig[6])))

    def _on_RaceControlMessages(self, ts, out) -> None:
        items = indexed((self.m.get("RaceControlMessages") or {}).get("Messages"))
        for item in items[self._rc_sent:]:
            if not isinstance(item, dict):
                continue
            out.append(ev.RaceControlMessage(
                ts=parse_ts(item.get("Utc")) or ts, category=item.get("Category") or "",
                flag=item.get("Flag"), scope=item.get("Scope"), message=item.get("Message") or "",
                lap=_int(item.get("Lap")), driver=_int(item.get("RacingNumber")),
                sector=_int(item.get("Sector"))))
        self._rc_sent = max(self._rc_sent, len(items))

    def _drv(self, num: int) -> _Driver:
        d = self.drivers.get(num)
        if d is None:
            d = self.drivers[num] = _Driver()
        return d

    def _on_TimingData(self, ts, out) -> None:
        lines = (self.m.get("TimingData") or {}).get("Lines") or {}
        for key, line in lines.items():
            if not isinstance(line, dict):
                continue
            num = _int(line.get("RacingNumber") or key)
            if num is None:
                continue
            d = self._drv(num)
            # position
            pos = _int(line.get("Position"))
            if pos is not None and pos != d.position:
                d.position = pos
                out.append(ev.PositionUpdate(ts=ts, driver=num, position=pos))
            # gaps
            if "GapToLeader" in line or "IntervalToPositionAhead" in line:
                gaps = (parse_gap(line.get("GapToLeader")),
                        parse_gap((line.get("IntervalToPositionAhead") or {}).get("Value")))
                if gaps != d.gaps:
                    d.gaps = gaps
                    out.append(ev.IntervalUpdate(ts=ts, driver=num, gap_to_leader=gaps[0], interval=gaps[1]))
            # sector times of the lap in progress (kept: the feed blanks them as the lap rolls over)
            for i, s in enumerate(indexed(line.get("Sectors"))[:3]):
                v = parse_lap_time((s or {}).get("Value")) if isinstance(s, dict) else None
                if v is not None:
                    d.sectors[i] = v
            self._pit_and_laps(num, d, line, ts, out)

    def _pit_and_laps(self, num: int, d: _Driver, line: dict, ts: datetime, out: list) -> None:
        in_pit = bool(line.get("InPit"))
        n = _int(line.get("NumberOfLaps"))
        if d.laps is not None and not d.in_pit and in_pit:  # pit entry
            d.pit_in_lap = True
            d.pit_enter_ts = ts
            d.pit_lap = d.laps + 1
        elif d.laps is not None and d.in_pit and not in_pit:  # pit exit
            dur = (ts - d.pit_enter_ts).total_seconds() if d.pit_enter_ts else None
            out.append(ev.PitStop(ts=ts, driver=num, lap_number=d.pit_lap, lane_duration=dur))
        d.in_pit = in_pit

        if d.laps is None:  # baseline: first sight of this driver once the session has started
            if not self._started():
                return
            base = n or 0
            d.laps = base
            d.seen_lt, d.lt_fresh = (line.get("LastLapTime") or {}).get("Value"), False
            d.out_lap = bool(line.get("PitOut"))
            d.pit_in_lap = in_pit
            if in_pit:
                d.pit_enter_ts, d.pit_lap = ts, base + 1
            # Joined mid-session: history is unknown. Seed what the snapshot does tell us: pit-stop
            # count (lap_number 0 = unknown), last lap and best lap (so Last/Best/tyre age are populated).
            for _ in range(_int(line.get("NumberOfPitStops")) or 0):
                out.append(ev.PitStop(ts=ts, driver=num, lap_number=0))
            best = line.get("BestLapTime") or {}
            bt, bl = parse_lap_time(best.get("Value")), _int(best.get("Lap"))
            lt = parse_lap_time((line.get("LastLapTime") or {}).get("Value"))
            if bt is not None and bl and bl < base:
                out.append(ev.LapCompleted(ts=ts, driver=num, lap_number=bl, lap_time=bt))
            if base > 0:
                out.append(ev.LapCompleted(ts=ts, driver=num, lap_number=base, lap_time=lt,
                                           sector_times=tuple(d.sectors)))
            cur = max(base, 1) if self._finished() else base + 1
            out.append(ev.LapStarted(ts=ts, driver=num, lap_number=cur, is_pit_out_lap=d.out_lap))
            return
        lt_val = (line.get("LastLapTime") or {}).get("Value")
        if lt_val != d.seen_lt:
            d.seen_lt = lt_val
            if lt_val:  # a new non-empty time (blank = reset at lap rollover, ignored)
                d.lt_fresh = True
        if n is not None and n > d.laps:
            if d.pending:  # previous lap never got a time: fallback on the next increment
                self._flush_lap(num, d, out)
            d.pending = {"n": n, "ts": ts, "sectors": tuple(d.sectors), "out_lap": d.out_lap,
                         "pit_in": d.pit_in_lap}
            d.out_lap = d.pit_in_lap
            d.pit_in_lap = False
            d.sectors = [None, None, None]
            d.laps = n
        if d.pending and d.lt_fresh:
            self._flush_lap(num, d, out)

    def _flush_lap(self, num: int, d: _Driver, out: list) -> None:
        """Emit LapCompleted (+ LapStarted of the next lap) for the pending lap using the current time."""
        p, d.pending = d.pending, None
        line = ((self.m.get("TimingData") or {}).get("Lines") or {}).get(str(num)) or {}
        lt = parse_lap_time((line.get("LastLapTime") or {}).get("Value")) if d.lt_fresh else None
        d.lt_fresh = False
        out.append(ev.LapCompleted(ts=p["ts"], driver=num, lap_number=p["n"], lap_time=lt,
                                   sector_times=p["sectors"], is_pit_out_lap=p["out_lap"],
                                   is_pit_in_lap=p["pit_in"]))
        if not self._finished():
            out.append(ev.LapStarted(ts=p["ts"], driver=num, lap_number=p["n"] + 1,
                                     is_pit_out_lap=p["pit_in"]))

    def _on_TimingAppData(self, ts, out) -> None:
        lines = (self.m.get("TimingAppData") or {}).get("Lines") or {}
        for key, line in lines.items():
            if not isinstance(line, dict):
                continue
            num = _int(line.get("RacingNumber") or key)
            if num is None:
                continue
            d = self._drv(num)
            stints = [s if isinstance(s, dict) else {} for s in indexed(line.get("Stints"))]
            driven_before = 0
            for i, s in enumerate(stints):
                start_laps = _int(s.get("StartLaps")) or 0
                sig = (str(s.get("Compound") or "UNKNOWN").upper(), str(s.get("New")).lower() == "true",
                       start_laps)
                if i == 0:
                    lap_start = 1
                else:
                    lap_start = driven_before + 1 if driven_before else (d.laps or 0) + 1
                if d.stints.get(i) != sig:
                    d.stints[i] = sig
                    out.append(ev.StintUpdate(ts=ts, driver=num, stint_number=i + 1, compound=sig[0],
                                              lap_start=lap_start, tyre_age_at_start=start_laps))
                driven_before += max(0, (_int(s.get("TotalLaps")) or 0) - start_laps)
