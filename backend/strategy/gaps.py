"""Closing rate between consecutive cars and estimated laps to get within DRS range.

RaceState only holds the latest interval, so GapTracker samples it once per driver lap and keeps a
short history per (driver, car ahead). History is reset when the car ahead changes or either car
pits, because the gap trend is meaningless across those events.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Deque, Dict, List, Optional, Tuple

from ..state.race_state import RaceState
from .pace import linfit

DRS_RANGE = 1.0
HISTORY = 6        # samples kept
MIN_SAMPLES = 3    # samples needed to estimate a rate
MAX_LAPS_TO_CATCH = 25.0
SETTLE_LAPS = 2    # laps ignored after an SC / VSC / red flag ends (field still bunched, tyres cold)
MAX_RATE = 2.5     # s/lap: faster "closing" is a pit-stop / SC artefact, not pace
MAX_JUMP = 4.0     # s between consecutive samples: larger jumps mean the gap was disturbed


@dataclass
class Closing:
    behind: int
    ahead: int
    interval: float
    rate: float                     # s/lap the gap shrinks by (> 0 = closing)
    laps_to_catch: Optional[float]  # laps until interval <= DRS_RANGE (0 if already inside)


def closing_rate(samples: List[Tuple[int, float]]) -> Optional[float]:
    """Positive = closing. samples: [(lap, interval)] -> -slope of the linear fit."""
    if len(samples) < MIN_SAMPLES:
        return None
    laps, gaps = zip(*samples)
    if any(abs(b - a) > MAX_JUMP for a, b in zip(gaps, gaps[1:])):
        return None
    _, slope = linfit([float(x) for x in laps], list(gaps))
    rate = -slope
    return rate if abs(rate) <= MAX_RATE else None


def laps_to_catch(interval: float, rate: Optional[float], target: float = DRS_RANGE) -> Optional[float]:
    if interval <= target:
        return 0.0
    if rate is None or rate <= 0.05:
        return None
    n = (interval - target) / rate
    return n if n <= MAX_LAPS_TO_CATCH else None


class GapTracker:
    def __init__(self) -> None:
        self._hist: Dict[int, Deque[Tuple[int, float]]] = {}
        self._key: Dict[int, tuple] = {}
        self._last_lap: Dict[int, int] = {}
        self._disturbed = False
        self._settle_until = 0

    @property
    def settling(self) -> bool:
        """True while gaps are unreliable: under SC/VSC/red/yellow and for SETTLE_LAPS after it."""
        return self._disturbed or self._lap_now > 0 and self._lap_now <= self._settle_until

    _lap_now = 0

    def update(self, state: RaceState) -> None:
        self._lap_now = max((d.completed_laps for d in state.drivers.values()), default=0)
        if state.track_status != "GREEN":
            self._disturbed = True
        elif self._disturbed:
            self._disturbed = False
            self._settle_until = self._lap_now + SETTLE_LAPS
        if self.settling:
            self._hist.clear()
            self._key.clear()
            self._last_lap.clear()
            return
        by_pos = sorted((d for d in state.drivers.values() if d.position), key=lambda d: d.position)
        for i in range(1, len(by_pos)):
            d, a = by_pos[i], by_pos[i - 1]
            if state.is_retired(d) or not isinstance(d.interval, (int, float)):
                continue
            if self._last_lap.get(d.number) == d.completed_laps:
                continue
            self._last_lap[d.number] = d.completed_laps
            key = (a.number, d.pit_stops, a.pit_stops)
            if self._key.get(d.number) != key or d.in_pit or a.in_pit:
                self._key[d.number] = key
                self._hist[d.number] = deque(maxlen=HISTORY)
                if d.in_pit or a.in_pit:
                    continue
            self._hist[d.number].append((d.completed_laps, float(d.interval)))

    def closing(self, state: RaceState) -> List[Closing]:
        out = []
        by_pos = sorted((d for d in state.drivers.values() if d.position), key=lambda d: d.position)
        for i in range(1, len(by_pos)):
            d, a = by_pos[i], by_pos[i - 1]
            h = self._hist.get(d.number)
            if not h or self._key.get(d.number, (None,))[0] != a.number or not isinstance(d.interval, (int, float)):
                continue
            rate = closing_rate(list(h))
            if rate is None:
                continue
            out.append(Closing(d.number, a.number, float(d.interval), rate,
                               laps_to_catch(float(d.interval), rate)))
        return out
