"""RaceState: built by applying normalized FeedEvents one at a time."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, List, Optional

from ..feed import events as ev
from .models import (DriverState, LapRecord, RaceControlEntry, Stint, Weather, worse)

RETIRE_IDLE_SECONDS = 300  # no lap activity this long while the leader is active => stopped/retired


class RaceState:
    def __init__(self) -> None:
        self.drivers: Dict[int, DriverState] = {}
        self.session_name = ""
        self.country = ""
        self.circuit = ""
        self.year = 0
        self.total_laps: Optional[int] = None  # unknown for OpenF1 unless set by caller
        self.lap_count = 0  # highest lap in progress (race leader's lap)
        self.track_status = "GREEN"
        self.weather = Weather()
        self.race_control: List[RaceControlEntry] = []
        self.clock: Optional[datetime] = None  # timestamp of last applied event
        self.race_start: Optional[datetime] = None
        self.finished = False  # chequered flag shown
        self.finished_at: Optional[datetime] = None

    # ------------------------------------------------------------------ apply
    def driver(self, number: int) -> DriverState:
        d = self.drivers.get(number)
        if d is None:
            d = self.drivers[number] = DriverState(number=number)
        return d

    def apply(self, e: ev.FeedEvent) -> None:
        if self.clock is None or e.ts > self.clock:
            self.clock = e.ts
        h = getattr(self, "_on_" + type(e).__name__, None)
        if h:
            h(e)

    def apply_all(self, events) -> "RaceState":
        for e in events:
            self.apply(e)
        return self

    def _on_SessionInfoEvent(self, e: ev.SessionInfoEvent) -> None:
        self.session_name, self.country, self.circuit, self.year = (
            e.session_name, e.country, e.circuit, e.year)
        if e.total_laps:
            self.total_laps = e.total_laps

    def _on_DriverInfo(self, e: ev.DriverInfo) -> None:
        d = self.driver(e.number)
        d.code, d.name, d.team, d.team_colour = e.code, e.name, e.team, e.team_colour

    def _on_PositionUpdate(self, e: ev.PositionUpdate) -> None:
        self.driver(e.driver).position = e.position

    def _on_IntervalUpdate(self, e: ev.IntervalUpdate) -> None:
        d = self.driver(e.driver)
        d.gap_to_leader, d.interval = e.gap_to_leader, e.interval

    def _on_StintUpdate(self, e: ev.StintUpdate) -> None:
        d = self.driver(e.driver)
        s = Stint(e.stint_number, e.compound, e.lap_start, e.tyre_age_at_start)
        for i, old in enumerate(d.stints):
            if old.number == s.number:
                d.stints[i] = s
                return
        d.stints.append(s)
        d.stints.sort(key=lambda x: x.number)

    def _on_LapStarted(self, e: ev.LapStarted) -> None:
        d = self.driver(e.driver)
        if self.race_start is None:
            self.race_start = e.ts
        d.current_lap = e.lap_number
        d.last_activity = e.ts
        d.lap_worst_status = self.track_status
        # A pit-out lap starts at the pit-lane timing line (== end of the pit-in lap, i.e. pit entry);
        # the car stays in_pit until the PitStop event (pit.date ~ pit exit, see convert.py).
        d.in_pit = e.is_pit_out_lap and e.lap_number > 1
        if e.lap_number > self.lap_count:
            self.lap_count = e.lap_number

    def _on_PitStop(self, e: ev.PitStop) -> None:
        d = self.driver(e.driver)
        d.pit_stops += 1
        d.in_pit = False
        d.last_activity = e.ts

    def _on_LapCompleted(self, e: ev.LapCompleted) -> None:
        d = self.driver(e.driver)
        d.completed_laps = max(d.completed_laps, e.lap_number)
        d.last_activity = e.ts
        if e.is_pit_in_lap:
            d.in_pit = True  # same instant as the next pit-out LapStarted; robust if that is missing
        if e.lap_time is not None:
            d.last_lap = e.lap_time
            if d.best_lap is None or e.lap_time < d.best_lap:
                d.best_lap = e.lap_time
        s = d.stint_for_lap(e.lap_number)
        d.laps[e.lap_number] = LapRecord(
            lap_number=e.lap_number, lap_time=e.lap_time, sector_times=e.sector_times,
            compound=s.compound if s else None,
            tyre_age=(s.tyre_age_at_start + e.lap_number - s.start_lap + 1) if s else None,
            track_status=d.lap_worst_status, pit_in=e.is_pit_in_lap, pit_out=e.is_pit_out_lap,
            ended_at=e.ts, stint_number=s.number if s else None, position=d.position)

    def _on_RaceControlMessage(self, e: ev.RaceControlMessage) -> None:
        self.race_control.append(RaceControlEntry(
            e.ts, e.category, e.flag, e.scope, e.message, e.lap, e.driver))
        if e.category == "Flag" and (e.flag or "").upper() == "CHEQUERED" and not self.finished:
            self.finished = True
            self.finished_at = e.ts

    def _on_TrackStatusUpdate(self, e: ev.TrackStatusUpdate) -> None:
        self.track_status = e.status
        for d in self.drivers.values():
            d.lap_worst_status = worse(d.lap_worst_status, e.status)

    def _on_WeatherUpdate(self, e: ev.WeatherUpdate) -> None:
        self.weather = Weather(e.air_temp, e.track_temp, e.humidity, e.pressure, e.rainfall,
                               e.wind_speed, e.wind_direction)

    # ---------------------------------------------------------------- queries
    def classification(self) -> List[DriverState]:
        """Drivers ordered by latest reported position (unknown positions last)."""
        return sorted(self.drivers.values(),
                      key=lambda d: (d.position is None, d.position or 0, d.number))

    def is_retired(self, d: DriverState) -> bool:
        """Heuristic: stopped / retired = no lap activity for 5 min while the leader is still moving
        (or, after the chequered flag, no crossing of the line near/after the flag)."""
        if d.last_activity is None or self.clock is None:
            return False
        if self.finished:
            return d.last_activity < self.finished_at - timedelta(seconds=RETIRE_IDLE_SECONDS)
        if self.track_status == "RED":
            return False
        leaders = [x.last_activity for x in self.drivers.values() if x.last_activity]
        if not leaders:
            return False
        newest = max(leaders)
        return (newest - d.last_activity).total_seconds() > RETIRE_IDLE_SECONDS

    def tower(self) -> List[dict]:
        """Compact rows for display/UI."""
        rows = []
        for d in self.classification():
            rows.append({
                "pos": d.position, "no": d.number, "code": d.code, "team": d.team,
                "gap": d.gap_to_leader, "int": d.interval, "last": d.last_lap, "best": d.best_lap,
                "lap": d.current_lap, "tyre": d.compound, "age": d.tyre_age,
                "new": d.stint.new if d.stint else None, "stops": d.pit_stops,
                "in_pit": d.in_pit, "retired": self.is_retired(d)})
        return rows
