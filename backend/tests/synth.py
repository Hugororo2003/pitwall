"""Tiny synthetic RaceState builders for strategy / alert unit tests."""
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from backend.state.models import DriverState, LapRecord, Stint
from backend.state.race_state import RaceState

T0 = datetime(2024, 3, 2, 15, 0, tzinfo=timezone.utc)


def lap_rec(n, t, age, compound="MEDIUM", stint=1, status="GREEN", pit_in=False, pit_out=False):
    return LapRecord(lap_number=n, lap_time=t, sector_times=(None, None, None), compound=compound,
                     tyre_age=age, track_status=status, pit_in=pit_in, pit_out=pit_out,
                     ended_at=T0 + timedelta(seconds=90 * n), stint_number=stint)


def add_driver(state: RaceState, no: int, pos: int, gap, interval=None, compound="MEDIUM", age=10,
               completed=10, stops=0, times: Optional[List[float]] = None, code: str = "") -> DriverState:
    d = state.driver(no)
    d.code = code or f"D{no:02d}"
    d.position, d.gap_to_leader, d.interval = pos, gap, interval
    d.completed_laps = d.current_lap = completed
    d.pit_stops = stops
    d.stints = [Stint(1, compound, completed - age + 1, 0)]
    d.last_activity = T0 + timedelta(seconds=90 * completed)
    if times:
        for i, t in enumerate(times):
            n = completed - len(times) + 1 + i
            d.laps[n] = lap_rec(n, t, n - d.stints[0].start_lap + 1, compound)
    return d


def make_state(circuit="Sakhir", total_laps=None) -> RaceState:
    s = RaceState()
    s.circuit = circuit
    s.race_start = T0
    s.clock = T0 + timedelta(seconds=900)
    s.total_laps = total_laps
    s.lap_count = 10
    return s
