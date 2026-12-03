"""'If driver X pits now': projected rejoin position and the cars around the rejoin point.

Uses gap-to-leader: the driver's new gap is gap + pit loss; every other car keeps its current gap.
Under a Safety Car / VSC the stop is cheaper because the field is slow: the loss is scaled by
SC_FACTOR (~50 %) / VSC_FACTOR (~65 %). These factors are rules of thumb (the real saving depends on
where the SC is when the car is in the lane).
Lapped cars (gap given as "+1 LAP") have no usable time gap: they are treated as being behind all
lead-lap cars.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

from ..state.race_state import RaceState

SC_FACTOR = 0.50
VSC_FACTOR = 0.65


def effective_pit_loss(loss: float, track_status: str) -> float:
    if track_status == "SC":
        return loss * SC_FACTOR
    if track_status == "VSC":
        return loss * VSC_FACTOR
    return loss


@dataclass
class PitProjection:
    driver: int
    current_pos: int
    rejoin_pos: int
    loss: float                      # seconds actually applied (after SC/VSC scaling)
    positions_lost: int
    car_ahead: Optional[int]
    gap_ahead: Optional[float]       # seconds to the car just ahead after rejoining
    car_behind: Optional[int]
    gap_behind: Optional[float]      # None when the car behind is lapped / nobody behind
    track_status: str = "GREEN"


def timed_cars(state: RaceState) -> List[Tuple[int, int, Optional[float]]]:
    """[(position, driver, gap_to_leader)] for running cars, by position. Leader gap 0.0; lapped -> None."""
    cars = []
    for d in state.drivers.values():
        if d.position is None or state.is_retired(d):
            continue
        g = d.gap_to_leader
        if d.position == 1:
            g = 0.0
        elif not isinstance(g, (int, float)):
            g = None
        cars.append((d.position, d.number, g))
    cars.sort()
    return cars


def project_pit(state: RaceState, driver: int, loss: float,
                track_status: Optional[str] = None) -> Optional[PitProjection]:
    status = track_status or state.track_status
    eff = effective_pit_loss(loss, status)
    cars = timed_cars(state)
    me = next((c for c in cars if c[1] == driver), None)
    if me is None or me[2] is None:
        return None
    t = me[2] + eff
    others = [c for c in cars if c[1] != driver]
    ahead = [c for c in others if c[2] is not None and c[2] <= t]
    behind = [c for c in others if c not in ahead]
    rejoin = len(ahead) + 1
    car_ahead = max(ahead, key=lambda c: c[2]) if ahead else None
    timed_behind = [c for c in behind if c[2] is not None]
    car_behind = min(timed_behind, key=lambda c: c[2]) if timed_behind else (behind[0] if behind else None)
    return PitProjection(
        driver=driver, current_pos=me[0], rejoin_pos=rejoin, loss=eff,
        positions_lost=rejoin - me[0],
        car_ahead=car_ahead[1] if car_ahead else None,
        gap_ahead=(t - car_ahead[2]) if car_ahead else None,
        car_behind=car_behind[1] if car_behind else None,
        gap_behind=(car_behind[2] - t) if car_behind and car_behind[2] is not None else None,
        track_status=status)
