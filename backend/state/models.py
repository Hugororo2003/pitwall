"""Typed race-state model."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Union

# Severity order used for "worst track status during a lap".
STATUS_SEVERITY = {"GREEN": 0, "YELLOW": 1, "VSC": 2, "SC": 3, "RED": 4}


def worse(a: str, b: str) -> str:
    return a if STATUS_SEVERITY.get(a, 0) >= STATUS_SEVERITY.get(b, 0) else b


@dataclass
class Stint:
    number: int
    compound: str
    start_lap: int
    tyre_age_at_start: int = 0

    @property
    def new(self) -> bool:
        return self.tyre_age_at_start == 0


@dataclass
class LapRecord:
    """One completed lap. `tyre_age` = laps on this set including this lap."""
    lap_number: int
    lap_time: Optional[float]
    sector_times: tuple
    compound: Optional[str]
    tyre_age: Optional[int]
    track_status: str  # worst status seen during the lap: GREEN/YELLOW/VSC/SC/RED
    pit_in: bool
    pit_out: bool
    ended_at: datetime
    stint_number: Optional[int] = None
    position: Optional[int] = None  # race position when the lap was completed


@dataclass
class DriverState:
    number: int
    code: str = ""
    name: str = ""
    team: str = ""
    team_colour: str = ""
    position: Optional[int] = None
    gap_to_leader: Union[float, str, None] = None  # seconds, "+1 LAP", or None
    interval: Union[float, str, None] = None
    current_lap: int = 0  # lap in progress (0 before the start)
    completed_laps: int = 0
    last_lap: Optional[float] = None
    best_lap: Optional[float] = None
    in_pit: bool = False
    pit_stops: int = 0
    stints: List[Stint] = field(default_factory=list)
    laps: Dict[int, LapRecord] = field(default_factory=dict)  # lap number -> record
    last_activity: Optional[datetime] = None
    # internal: worst track status seen during the lap in progress
    lap_worst_status: str = "GREEN"

    @property
    def stint(self) -> Optional[Stint]:
        return self.stints[-1] if self.stints else None

    @property
    def compound(self) -> Optional[str]:
        return self.stint.compound if self.stint else None

    @property
    def tyre_age(self) -> Optional[int]:
        """Laps run on the current set (including laps before it was fitted, for used sets)."""
        s = self.stint
        if s is None:
            return None
        return s.tyre_age_at_start + max(0, self.completed_laps - s.start_lap + 1)

    def stint_for_lap(self, lap: int) -> Optional[Stint]:
        best = None
        for s in self.stints:
            if s.start_lap <= lap and (best is None or s.start_lap >= best.start_lap):
                best = s
        return best


@dataclass
class Weather:
    air_temp: Optional[float] = None
    track_temp: Optional[float] = None
    humidity: Optional[float] = None
    pressure: Optional[float] = None
    rainfall: bool = False
    wind_speed: Optional[float] = None
    wind_direction: Optional[int] = None


@dataclass
class RaceControlEntry:
    ts: datetime
    category: str
    flag: Optional[str]
    scope: Optional[str]
    message: str
    lap: Optional[int]
    driver: Optional[int]
