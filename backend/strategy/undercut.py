"""Undercut threat: the car behind pits first, uses fresher tyres and comes out ahead.

Model (rule of thumb): B (behind) stops, A (ahead) answers UNDERCUT_LAPS laps later. In that window B
gains `fresh_gain` per lap on its new tyres relative to staying on the old ones, except the out-lap
(cold tyres): total gain = fresh_gain * (UNDERCUT_LAPS - 1). The threat exists when
  - B is within pit_loss + margin of A (otherwise B rejoins in traffic), and
  - B's tyres are older than (or as old as) A's and past MIN_AGE laps, A is not on a fresh set, and
  - estimated gain > interval (B ends the sequence ahead).
`fresh_gain` = B's degradation (s/lap, measured or compound default) * (age - 1), capped at MAX_GAIN.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from ..state.race_state import RaceState
from .pace import StintPace, degradation_rate

UNDERCUT_LAPS = 3
MARGIN = 2.0
MIN_AGE = 11
MIN_DEFENDER_AGE = 6
MAX_GAIN_PER_LAP = 1.2
MIN_AGE_FACTOR = 0.85  # of the compound window age used by the alert engine (SOFT 10 / MEDIUM 14 / HARD 18)
MIN_AGE_BY_COMPOUND = {"SOFT": 10, "MEDIUM": 14, "HARD": 18, "INTERMEDIATE": 8, "WET": 8}


@dataclass
class UndercutThreat:
    attacker: int
    defender: int
    interval: float
    gain: float
    fresh_gain_per_lap: float
    attacker_age: int
    defender_age: int

    @property
    def margin(self) -> float:
        return self.gain - self.interval


def fresh_gain_per_lap(age: int, compound: Optional[str], pace: Optional[StintPace]) -> float:
    return min(MAX_GAIN_PER_LAP, degradation_rate(pace, compound) * max(0, age - 1))


def undercut_threats(state: RaceState, pit_loss: float,
                     paces: Optional[Dict[int, StintPace]] = None, max_position: int = 10) -> List[UndercutThreat]:
    paces = paces or {}
    out: List[UndercutThreat] = []
    by_pos = sorted((d for d in state.drivers.values() if d.position), key=lambda d: d.position)
    for i in range(1, len(by_pos)):
        b, a = by_pos[i], by_pos[i - 1]
        if b.position > max_position:
            continue
        if state.is_retired(a) or state.is_retired(b) or a.in_pit or b.in_pit:
            continue
        if not isinstance(b.interval, (int, float)) or b.interval <= 0:
            continue
        if b.tyre_age is None or a.tyre_age is None:
            continue
        min_age = max(MIN_AGE, MIN_AGE_FACTOR * MIN_AGE_BY_COMPOUND.get((b.compound or "").upper(), 14))
        if b.tyre_age < min_age or a.tyre_age < MIN_DEFENDER_AGE or b.tyre_age < a.tyre_age:
            continue
        if b.interval > pit_loss + MARGIN:
            continue
        g = fresh_gain_per_lap(b.tyre_age, b.compound, paces.get(b.number))
        gain = g * (UNDERCUT_LAPS - 1)
        if gain > b.interval:
            out.append(UndercutThreat(b.number, a.number, float(b.interval), gain, g,
                                      b.tyre_age, a.tyre_age))
    return out
