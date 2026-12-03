"""Pit-lane time loss: how many seconds a stop costs compared with staying out.

Two sources, blended:
1. Estimated from the session itself: for every green-flag stop, (in-lap + out-lap) minus twice the
   driver's clean pace around the stop. This includes pit-lane travel and the stationary time.
   (The pit-lane duration from OpenF1 `pit` is not kept by RaceState; the lap-delta method also
   captures the in/out-lap penalty, which is what matters for position.)
2. A fallback table of APPROXIMATE typical values per circuit (seconds; rounded, from public
   estimates, will be off by a few seconds in either direction) and a 22 s default.
FastF1 history is deliberately not required. A caller may pass its own table via `fallback_table`.
"""
from __future__ import annotations

from dataclasses import dataclass
from statistics import median
from typing import Dict, List, Optional

from ..state.race_state import RaceState

DEFAULT_PIT_LOSS = 22.0
MIN_SAMPLES = 3          # stops needed before the session estimate fully replaces the fallback
SANE_RANGE = (12.0, 45.0)

# Approximate typical total time loss per stop (s), keyed by lowercase OpenF1 circuit_short_name.
FALLBACK_PIT_LOSS: Dict[str, float] = {
    "sakhir": 22.0, "jeddah": 19.0, "melbourne": 21.0, "suzuka": 22.0, "shanghai": 23.0,
    "miami": 20.0, "imola": 27.0, "monaco": 20.0, "montreal": 18.0, "catalunya": 22.0,
    "barcelona": 22.0, "spielberg": 20.0, "silverstone": 20.0, "hungaroring": 21.0,
    "spa-francorchamps": 19.0, "zandvoort": 17.0, "monza": 24.0, "baku": 20.0,
    "singapore": 26.0, "marina bay": 26.0, "austin": 20.0, "mexico city": 22.0,
    "interlagos": 21.0, "las vegas": 20.0, "lusail": 24.0, "yas marina circuit": 22.0,
    "yas island": 22.0,
}


@dataclass
class PitLossEstimate:
    seconds: float
    source: str        # "session" | "mixed" | "fallback" | "default"
    samples: int
    fallback: float


def fallback_pit_loss(circuit: str, table: Optional[Dict[str, float]] = None) -> Optional[float]:
    return (table or FALLBACK_PIT_LOSS).get((circuit or "").strip().lower())


def stop_samples(state: RaceState) -> List[float]:
    """One loss value per green-flag stop observed so far."""
    out: List[float] = []
    for d in state.drivers.values():
        for n, rec in d.laps.items():
            if not rec.pit_in or n <= 1 or rec.lap_time is None:
                continue
            nxt = d.laps.get(n + 1)
            if nxt is None or nxt.lap_time is None or not nxt.pit_out:
                continue
            if rec.track_status != "GREEN" or nxt.track_status != "GREEN":
                continue

            def clean(ns):
                vals = []
                for k in ns:
                    r = d.laps.get(k)
                    if (r and r.lap_time and not r.pit_in and not r.pit_out and k > 1
                            and r.track_status == "GREEN"):
                        vals.append(r.lap_time)
                return vals

            before = clean(range(n - 3, n))
            after = clean(range(n + 2, n + 5))
            if len(before) < 2:
                continue
            # average of before/after medians cancels fuel burn and fresh-tyre gain to first order
            base = median(before) if len(after) < 2 else (median(before) + median(after)) / 2
            loss = rec.lap_time + nxt.lap_time - 2 * base
            if SANE_RANGE[0] <= loss <= SANE_RANGE[1]:
                out.append(loss)
    return out


def estimate_pit_loss(state: RaceState, fallback_table: Optional[Dict[str, float]] = None) -> PitLossEstimate:
    fb = fallback_pit_loss(state.circuit, fallback_table)
    base = fb if fb is not None else DEFAULT_PIT_LOSS
    samples = stop_samples(state)
    if not samples:
        return PitLossEstimate(base, "fallback" if fb is not None else "default", 0, base)
    est = median(samples)
    w = min(1.0, len(samples) / MIN_SAMPLES)
    secs = w * est + (1 - w) * base
    return PitLossEstimate(round(secs, 1), "session" if w >= 1 else "mixed", len(samples), base)
