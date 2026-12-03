"""Normalized event model shared by every feed source (OpenF1 replay, future live SignalR)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional, Union


@dataclass(frozen=True)
class Event:
    ts: datetime  # timezone-aware UTC


@dataclass(frozen=True)
class SessionInfoEvent(Event):
    session_key: Optional[int] = None
    meeting_name: str = ""
    country: str = ""
    circuit: str = ""
    session_name: str = ""
    year: int = 0
    total_laps: Optional[int] = None  # not provided by OpenF1; may be filled by other sources


@dataclass(frozen=True)
class DriverInfo(Event):
    number: int = 0
    code: str = ""
    name: str = ""
    team: str = ""
    team_colour: str = ""  # hex without '#'


@dataclass(frozen=True)
class LapStarted(Event):
    driver: int = 0
    lap_number: int = 0
    is_pit_out_lap: bool = False


@dataclass(frozen=True)
class LapCompleted(Event):
    driver: int = 0
    lap_number: int = 0
    lap_time: Optional[float] = None  # seconds; None if not timed
    sector_times: tuple = (None, None, None)
    is_pit_out_lap: bool = False
    is_pit_in_lap: bool = False


@dataclass(frozen=True)
class PositionUpdate(Event):
    driver: int = 0
    position: int = 0


@dataclass(frozen=True)
class IntervalUpdate(Event):
    driver: int = 0
    # float seconds, or a string such as "+1 LAP" for lapped cars, or None (leader / unknown)
    gap_to_leader: Union[float, str, None] = None
    interval: Union[float, str, None] = None


@dataclass(frozen=True)
class StintUpdate(Event):
    """Emitted when the stint's first lap starts (does not leak the stint end)."""
    driver: int = 0
    stint_number: int = 1
    compound: str = "UNKNOWN"
    lap_start: int = 1
    tyre_age_at_start: int = 0  # 0 == new set


@dataclass(frozen=True)
class PitStop(Event):
    driver: int = 0
    lap_number: int = 0
    lane_duration: Optional[float] = None
    stop_duration: Optional[float] = None


@dataclass(frozen=True)
class RaceControlMessage(Event):
    category: str = ""
    flag: Optional[str] = None
    scope: Optional[str] = None
    message: str = ""
    lap: Optional[int] = None
    driver: Optional[int] = None
    sector: Optional[int] = None


@dataclass(frozen=True)
class TrackStatusUpdate(Event):
    status: str = "GREEN"  # GREEN | YELLOW | VSC | SC | RED


@dataclass(frozen=True)
class WeatherUpdate(Event):
    air_temp: Optional[float] = None
    track_temp: Optional[float] = None
    humidity: Optional[float] = None
    pressure: Optional[float] = None
    rainfall: bool = False
    wind_speed: Optional[float] = None
    wind_direction: Optional[int] = None


FeedEvent = Union[
    SessionInfoEvent, DriverInfo, LapStarted, LapCompleted, PositionUpdate, IntervalUpdate,
    StintUpdate, PitStop, RaceControlMessage, TrackStatusUpdate, WeatherUpdate,
]
