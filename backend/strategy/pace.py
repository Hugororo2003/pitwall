"""Clean-lap filtering, per-stint pace/degradation fit and tyre-cliff detection."""
from __future__ import annotations

from dataclasses import dataclass
from statistics import median, pstdev
from typing import List, Optional, Tuple

from ..state.models import DriverState, LapRecord

OUTLIER_RATIO = 1.07     # drop laps slower than 107 % of the stint median
MIN_FIT_LAPS = 5         # clean laps needed for a slope
MIN_CLIFF_LAPS = 9       # clean laps needed to test for a cliff (fit on all but the last two)
FUEL_CORRECTION = 0.035  # s/lap, approx. lap-time gain from burning fuel; added back to the slope
CLIFF_MIN_DELTA = 0.7    # s: both recent laps must be slower than the trend by at least this
DEFAULT_DEG = {"SOFT": 0.12, "MEDIUM": 0.08, "HARD": 0.05, "INTERMEDIATE": 0.10, "WET": 0.10}


@dataclass
class StintPace:
    driver: int
    stint_number: int
    compound: Optional[str]
    laps_used: int
    current_pace: Optional[float]      # fitted lap time at the current tyre age (s)
    slope: Optional[float]             # raw s/lap vs tyre age (includes the fuel effect)
    degradation: Optional[float]       # slope + fuel correction: tyre-only s/lap
    cliff: bool = False
    cliff_delta: float = 0.0           # mean residual of the last two laps vs trend (s)


def is_clean(rec: LapRecord) -> bool:
    return (rec.lap_time is not None and rec.lap_number > 1 and not rec.pit_in and not rec.pit_out
            and rec.track_status == "GREEN" and rec.tyre_age is not None)


def clean_laps(d: DriverState, stint_number: Optional[int] = None) -> List[LapRecord]:
    """Clean laps (sorted) of one stint (default: the current one), outliers removed."""
    if stint_number is None:
        stint_number = d.stint.number if d.stint else None
    recs = [r for r in d.laps.values() if is_clean(r) and r.stint_number == stint_number]
    recs.sort(key=lambda r: r.lap_number)
    if len(recs) < 3:
        return recs
    med = median(r.lap_time for r in recs)
    return [r for r in recs if r.lap_time <= OUTLIER_RATIO * med]


def linfit(xs: List[float], ys: List[float]) -> Tuple[float, float]:
    """Least squares y = a + b x; returns (a, b)."""
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return my, 0.0
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    return my - b * mx, b


def stint_pace(d: DriverState, stint_number: Optional[int] = None) -> Optional[StintPace]:
    recs = clean_laps(d, stint_number)
    if not recs:
        return None
    s = d.stint if stint_number is None else next((x for x in d.stints if x.number == stint_number), None)
    sn = s.number if s else recs[0].stint_number
    comp = s.compound if s else recs[0].compound
    ages = [float(r.tyre_age) for r in recs]
    times = [r.lap_time for r in recs]
    if len(recs) < MIN_FIT_LAPS:
        return StintPace(d.number, sn, comp, len(recs), median(times), None, None)
    a, b = linfit(ages, times)
    cur_age = float(d.tyre_age) if (d.tyre_age is not None and stint_number is None) else ages[-1]
    pace = a + b * cur_age
    cliff, delta = False, 0.0
    if len(recs) >= MIN_CLIFF_LAPS:
        a2, b2 = linfit(ages[:-2], times[:-2])
        res = [t - (a2 + b2 * x) for x, t in zip(ages, times)]
        sd = pstdev(res[:-2]) if len(res) > 3 else 0.0
        last = res[-2:]
        recent = (recs[-1].lap_number >= d.completed_laps - 1
                  and recs[-1].lap_number - recs[-2].lap_number == 1)
        thr = max(CLIFF_MIN_DELTA, 2.5 * sd)
        delta = sum(last) / 2
        cliff = recent and all(r >= thr for r in last)
    return StintPace(d.number, sn, comp, len(recs), pace, b, b + FUEL_CORRECTION, cliff, delta)


def degradation_rate(p: Optional[StintPace], compound: Optional[str]) -> float:
    """Tyre-only s/lap: measured when available (clamped to a sane range), else a compound default."""
    if p is not None and p.degradation is not None:
        return min(0.25, max(0.02, p.degradation))
    return DEFAULT_DEG.get((compound or "").upper(), 0.08)
