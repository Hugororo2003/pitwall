"""AlertEngine: turns the evolving RaceState into prioritised, de-duplicated Spanish alerts.

Call `engine.process(state, event)` right after `state.apply(event)`. Per-lap rules run once, when the
race leader's lap count advances; race-control, track-status and weather rules run on their events.

Anti-spam: every alert has a key; a key is not raised again until `cooldown` laps have passed (the
key includes the driver / stint / neutralisation period so unrelated alerts do not suppress each
other), and each rule has a per-lap cap. Favourites (optional) raise priority one level; with
`only_favourites=True` alerts that mention drivers but none of the favourites are dropped.
"""
from __future__ import annotations

import re
from collections import deque
from typing import Deque, Dict, Iterable, List, Optional, Set, Tuple

from ..feed import events as ev
from ..state.models import DriverState
from ..state.race_state import RaceState
from ..strategy.gaps import GapTracker
from ..strategy.pace import StintPace, stint_pace
from ..strategy.pit_loss import PitLossEstimate, estimate_pit_loss
from ..strategy.projection import PitProjection, effective_pit_loss, project_pit
from ..strategy.undercut import UNDERCUT_LAPS, undercut_threats
from .models import (CHEAP_STOP, CLOSING, PIT_WINDOW, RACE_CONTROL, TRACK_STATUS, TYRE_CLIFF,
                     UNDERCUT, WEATHER, Alert, bump)

COMPOUND_ES = {"SOFT": "blando", "MEDIUM": "medio", "HARD": "duro", "INTERMEDIATE": "intermedio",
               "WET": "lluvia"}
# Laps on a set before a stop window is considered, by compound.
MIN_AGE = {"SOFT": 10, "MEDIUM": 14, "HARD": 18, "INTERMEDIATE": 8, "WET": 8}
DEFAULT_MIN_AGE = 14
NEUTRAL = ("SC", "VSC")


def _n(x: float, digits: int = 1) -> str:
    """Spanish decimal comma."""
    return f"{x:.{digits}f}".replace(".", ",")


class AlertEngine:
    # --- tunables (see README / tuning notes) ---
    PIT_MIN_LAP = 6
    PIT_MAX_STOPS_DONE = 1          # no window alerts once a driver has stopped this many times
    PIT_CLEAN_AIR = 2.0             # s of free road to the car ahead after rejoining
    PIT_MAX_POS_LOST = 1
    PIT_OLD_FACTOR = 1.3            # tyres this much past the compound threshold accept more loss
    PIT_OLD_MAX_POS_LOST = 3
    PIT_NONFAV_TOP = 10             # without favourites only the top N are evaluated
    MIN_LAPS_REMAINING = 8          # no window / undercut alerts in the final laps (if total known)
    CLIFF_MIN_INTERVAL = 1.2        # ignore cliff signals while following another car this closely
    CLOSING_MIN_RATE = 0.25         # s/lap
    CLOSING_MAX_LAPS = 12
    CLOSING_MAX_INTERVAL = 8.0
    TEMP_DELTA = 4.0                # degrees C of track temperature change that is worth an alert
    CAPS = {PIT_WINDOW: 2, UNDERCUT: 2, CLOSING: 2, TYRE_CLIFF: 2, CHEAP_STOP: 4}
    COOLDOWN = {PIT_WINDOW: 10, UNDERCUT: 6, CLOSING: 8, TYRE_CLIFF: 10}

    def __init__(self, favourites: Optional[Iterable[int]] = None, only_favourites: bool = False,
                 history_size: int = 200, fallback_table: Optional[Dict[str, float]] = None,
                 first_id: int = 1) -> None:
        self.favourites: Set[int] = set(favourites or ())
        self.only_favourites = only_favourites
        self.history: Deque[Alert] = deque(maxlen=history_size)
        self.fallback_table = fallback_table
        self.gaps = GapTracker()
        self._next_id = first_id
        self._last: Dict[tuple, int] = {}         # alert key -> lap last raised
        self._eval_lap = 0
        self._cheap_count: Dict[int, int] = {}
        self._prev_status = "GREEN"
        self._neutral_id = 0
        self._wx_base: Optional[Tuple[bool, Optional[float]]] = None
        self._wx_rain_pending: Optional[bool] = None
        self.pit_loss: Optional[PitLossEstimate] = None

    # ------------------------------------------------------------- public
    def set_favourites(self, drivers: Iterable[int], only: Optional[bool] = None) -> None:
        self.favourites = set(drivers)
        if only is not None:
            self.only_favourites = only

    def process(self, state: RaceState, e: ev.FeedEvent, quiet: bool = False) -> List[Alert]:
        """Evaluate after `state.apply(e)`. With quiet=True the engine's memory (cooldowns, gap
        history) is updated but nothing is recorded or returned (used when fast-forwarding a seek)."""
        first_id = self._next_id
        out: List[Alert] = []
        if isinstance(e, ev.WeatherUpdate):
            self._weather(state, out)
        elif state.race_start is None or e.ts < state.race_start:
            return out
        elif isinstance(e, ev.RaceControlMessage):
            self._race_control(state, e, out)
        elif isinstance(e, ev.TrackStatusUpdate):
            self._track_status(state, out)
        elif isinstance(e, ev.LapCompleted):
            self.gaps.update(state)
            lap = max((d.completed_laps for d in state.drivers.values()), default=0)
            if lap > self._eval_lap:
                self._eval_lap = lap
                if not state.finished:
                    self._on_lap(state, lap, out)
        if quiet:
            self._next_id = first_id
            return []
        for a in out:
            self.history.append(a)
        return out

    # ------------------------------------------------------------ helpers
    def _name(self, state: RaceState, no: int) -> str:
        d = state.drivers.get(no)
        return d.code if d and d.code else f"#{no}"

    def _emit(self, state: RaceState, out: List[Alert], typ: str, priority: str, drivers: List[int],
              text: str, key: Optional[tuple] = None, cooldown: int = 0, lap: Optional[int] = None) -> Optional[Alert]:
        lap = state.lap_count if lap is None else lap
        if key is not None:
            last = self._last.get(key)
            if last is not None and lap - last < cooldown:
                return None
        involved = bool(set(drivers) & self.favourites)
        if self.only_favourites and self.favourites and drivers and not involved:
            return None
        if key is not None:
            self._last[key] = lap
        if involved:
            priority = bump(priority)
        a = Alert(id=f"a{self._next_id}", type=typ, priority=priority, drivers=list(drivers), lap=lap,
                  text=text, timestamp=state.clock)
        self._next_id += 1
        out.append(a)
        return a

    def _candidates(self, state: RaceState) -> List[DriverState]:
        """Drivers worth evaluating: running, not in the pit lane; favourites only if any are set,
        otherwise the top PIT_NONFAV_TOP."""
        ds = [d for d in state.drivers.values()
              if d.position and not d.in_pit and not state.is_retired(d)]
        ds.sort(key=lambda d: d.position)
        if self.favourites:
            fav = [d for d in ds if d.number in self.favourites]
            if fav:
                return fav
        return ds[:self.PIT_NONFAV_TOP]

    def _remaining(self, state: RaceState, lap: int) -> Optional[int]:
        return state.total_laps - lap if state.total_laps else None

    def _fav_first(self, items, driver_of):
        return sorted(items, key=lambda it: 0 if driver_of(it) in self.favourites else 1)

    # --------------------------------------------------------- lap rules
    def _on_lap(self, state: RaceState, lap: int, out: List[Alert]) -> None:
        self.pit_loss = estimate_pit_loss(state, self.fallback_table)
        status = state.track_status
        if status == "RED":
            return
        if status in NEUTRAL:
            self._cheap_stops(state, lap, out)
            return
        if status != "GREEN":      # yellow: gaps and pace are not representative
            return
        paces: Dict[int, StintPace] = {}
        for d in state.drivers.values():
            p = stint_pace(d)
            if p is not None:
                paces[d.number] = p
        remaining = self._remaining(state, lap)
        late = remaining is not None and remaining < self.MIN_LAPS_REMAINING
        settling = self.gaps.settling   # restart after SC/VSC/red: gaps are bunching artefacts
        if not late and not settling:
            self._pit_windows(state, lap, out)
            self._undercuts(state, lap, paces, out)
        if not settling:
            self._closing(state, lap, out)
        self._cliffs(state, lap, paces, out)

    def _pit_windows(self, state: RaceState, lap: int, out: List[Alert]) -> None:
        if lap < self.PIT_MIN_LAP:
            return
        found = []
        for d in self._candidates(state):
            if d.pit_stops > self.PIT_MAX_STOPS_DONE or d.tyre_age is None:
                continue
            min_age = MIN_AGE.get((d.compound or "").upper(), DEFAULT_MIN_AGE)
            if d.tyre_age < min_age:
                continue
            pr = project_pit(state, d.number, self.pit_loss.seconds, "GREEN")
            if pr is None:
                continue
            old = d.tyre_age >= self.PIT_OLD_FACTOR * min_age
            max_lost = self.PIT_OLD_MAX_POS_LOST if old else self.PIT_MAX_POS_LOST
            if pr.positions_lost > max_lost:
                continue
            if pr.gap_ahead is not None and pr.gap_ahead < self.PIT_CLEAN_AIR:
                continue
            found.append((d, pr))
        found = self._fav_first(sorted(found, key=lambda x: x[1].positions_lost), lambda x: x[0].number)
        n = 0
        for d, pr in found:
            if n >= self.CAPS[PIT_WINDOW]:
                break
            key = (PIT_WINDOW, d.number, d.stint.number if d.stint else 0)
            drivers = [d.number] + ([pr.car_ahead] if pr.car_ahead else [])
            if self._emit(state, out, PIT_WINDOW, "media", drivers, self._pit_text(state, d, pr),
                          key, self.COOLDOWN[PIT_WINDOW], lap):
                n += 1

    def _pit_text(self, state: RaceState, d: DriverState, pr: PitProjection) -> str:
        who = self._name(state, d.number)
        lost = ("sin perder posiciones" if pr.positions_lost <= 0
                else f"perdiendo {pr.positions_lost} " + ("posiciones" if pr.positions_lost > 1 else "posición"))
        air = ""
        if pr.car_ahead is not None and pr.gap_ahead is not None:
            air = f", con {_n(pr.gap_ahead)} s de pista libre hasta {self._name(state, pr.car_ahead)}"
        behind = ""
        if pr.car_behind is not None and pr.gap_behind is not None:
            behind = f" y {_n(pr.gap_behind)} s sobre {self._name(state, pr.car_behind)}"
        comp = COMPOUND_ES.get((d.compound or "").upper(), "")
        return (f"Ventana de parada para {who}: si para ahora sale P{pr.rejoin_pos} ({lost}){air}{behind}. "
                f"Neumático {comp} de {d.tyre_age} vueltas; pérdida en boxes ~{_n(pr.loss, 0)} s.")

    def _undercuts(self, state: RaceState, lap: int, paces: Dict[int, StintPace], out: List[Alert]) -> None:
        threats = undercut_threats(state, self.pit_loss.seconds, paces)
        threats.sort(key=lambda t: (0 if (t.attacker in self.favourites or t.defender in self.favourites) else 1,
                                    -t.margin))
        n = 0
        for t in threats:
            if n >= self.CAPS[UNDERCUT]:
                break
            a, b = self._name(state, t.attacker), self._name(state, t.defender)
            ad = state.drivers[t.attacker]
            comp = COMPOUND_ES.get((ad.compound or "").upper(), "")
            text = (f"Amenaza de undercut: {a} (P{ad.position}, neumático {comp} de {t.attacker_age} vueltas) "
                    f"está a {_n(t.interval)} s de {b} (neumático de {t.defender_age}) y, si para ahora, "
                    f"podría ganar ~{_n(t.gain)} s con neumático nuevo en {UNDERCUT_LAPS} vueltas.")
            if self._emit(state, out, UNDERCUT, "media", [t.attacker, t.defender], text,
                          (UNDERCUT, t.attacker, t.defender), self.COOLDOWN[UNDERCUT], lap):
                n += 1

    def _closing(self, state: RaceState, lap: int, out: List[Alert]) -> None:
        items = []
        for c in self.gaps.closing(state):
            if (c.interval <= 1.0 or c.interval > self.CLOSING_MAX_INTERVAL or c.rate < self.CLOSING_MIN_RATE
                    or c.laps_to_catch is None or c.laps_to_catch > self.CLOSING_MAX_LAPS):
                continue
            d = state.drivers[c.behind]
            if d.in_pit or d.tyre_age is None or d.tyre_age <= 1:
                continue
            items.append(c)
        items = self._fav_first(sorted(items, key=lambda c: c.laps_to_catch),
                                lambda c: c.behind if c.behind in self.favourites else c.ahead)
        n = 0
        for c in items:
            if n >= self.CAPS[CLOSING]:
                break
            b, a = self._name(state, c.behind), self._name(state, c.ahead)
            laps = max(1, round(c.laps_to_catch))
            when = "en aproximadamente 1 vuelta" if laps == 1 else f"en unas {laps} vueltas"
            text = (f"{b} recorta {_n(c.rate)} s por vuelta a {a} (diferencia {_n(c.interval)} s): "
                    f"le alcanza {when} (zona DRS).")
            prio = "media" if laps <= 4 else "baja"
            if self._emit(state, out, CLOSING, prio, [c.behind, c.ahead], text,
                          (CLOSING, c.behind, c.ahead), self.COOLDOWN[CLOSING], lap):
                n += 1

    def _cliffs(self, state: RaceState, lap: int, paces: Dict[int, StintPace], out: List[Alert]) -> None:
        items = []
        for no, p in paces.items():
            d = state.drivers[no]
            if p.cliff and not d.in_pit and not state.is_retired(d):
                if isinstance(d.interval, (int, float)) and d.interval <= self.CLIFF_MIN_INTERVAL:
                    continue  # stuck in dirty air: the slow laps are not (only) the tyres
                if self.favourites and no not in self.favourites and d.position and d.position > self.PIT_NONFAV_TOP:
                    continue
                items.append((d, p))
        items = self._fav_first(sorted(items, key=lambda x: -x[1].cliff_delta), lambda x: x[0].number)
        n = 0
        for d, p in items:
            if n >= self.CAPS[TYRE_CLIFF]:
                break
            comp = COMPOUND_ES.get((d.compound or "").upper(), "")
            text = (f"Caída de neumático en {self._name(state, d.number)}: sus dos últimas vueltas son "
                    f"~{_n(p.cliff_delta)} s más lentas que su tendencia con el {comp} de {d.tyre_age} vueltas. "
                    f"Conviene plantear la parada.")
            if self._emit(state, out, TYRE_CLIFF, "media", [d.number], text,
                          (TYRE_CLIFF, d.number, p.stint_number), self.COOLDOWN[TYRE_CLIFF], lap):
                n += 1

    # ------------------------------------------------- SC / VSC cheap stop
    def _track_status(self, state: RaceState, out: List[Alert]) -> None:
        status = state.track_status
        prev, self._prev_status = self._prev_status, status
        self.gaps.update(state)
        if status == prev:
            return
        if status in NEUTRAL and prev not in NEUTRAL:
            self._neutral_id += 1
            loss = (self.pit_loss or estimate_pit_loss(state, self.fallback_table)).seconds
            cheap = effective_pit_loss(loss, status)
            name = "Safety Car" if status == "SC" else "Safety Car virtual (VSC)"
            self._emit(state, out, TRACK_STATUS, "alta", [],
                       f"{name}: parar cuesta ahora ~{_n(cheap, 0)} s en vez de ~{_n(loss, 0)} s. "
                       f"Buen momento para parar si el neumático está gastado.",
                       (TRACK_STATUS, "neutral", self._neutral_id), 0)
            if self.pit_loss is None:
                self.pit_loss = estimate_pit_loss(state, self.fallback_table)
            self._cheap_stops(state, state.lap_count, out)
        elif status == "GREEN" and prev in NEUTRAL:
            self._emit(state, out, TRACK_STATUS, "baja", [], "Pista en verde: fin de la neutralización.",
                       (TRACK_STATUS, "green", self._neutral_id), 0)

    def _cheap_stops(self, state: RaceState, lap: int, out: List[Alert]) -> None:
        """Under SC/VSC: who gains by stopping now. Favourites first, else the top 10 plus anyone on an
        old tyre whose stop costs at most one place; at most CAPS[CHEAP_STOP] alerts per evaluation,
        each driver once per neutralisation."""
        status = state.track_status
        loss = (self.pit_loss or estimate_pit_loss(state, self.fallback_table)).seconds
        rem = self._remaining(state, lap)
        if rem is not None and rem < 4:
            return
        running = [d for d in state.drivers.values()
                   if d.position and not d.in_pit and not state.is_retired(d)]
        favs = [d for d in running if d.number in self.favourites]
        found = []
        for d in running:
            if d.tyre_age is None or d.tyre_age < 4 or d.pit_stops > 2 or lap < 2:
                continue
            min_age = MIN_AGE.get((d.compound or "").upper(), DEFAULT_MIN_AGE)
            old = d.tyre_age >= 0.7 * min_age
            if favs:
                if d not in favs:
                    continue
            elif d.position > self.PIT_NONFAV_TOP and not old:
                continue
            cheap = project_pit(state, d.number, loss, status)
            normal = project_pit(state, d.number, loss, "GREEN")
            if cheap is None or normal is None:
                continue
            found.append((d, cheap, normal, old))
        found.sort(key=lambda x: (x[0].number not in self.favourites,
                                  -(x[2].positions_lost - x[1].positions_lost),
                                  x[1].positions_lost, -x[0].tyre_age))
        n = self._cheap_count.get(lap, 0)   # cap is per lap, shared by the status event and the lap check
        for d, cheap, normal, old in found:
            if n >= self.CAPS[CHEAP_STOP]:
                break
            saved = normal.positions_lost - cheap.positions_lost
            who = self._name(state, d.number)
            comp = COMPOUND_ES.get((d.compound or "").upper(), "")
            lost = ("sin perder posiciones" if cheap.positions_lost <= 0 else
                    f"pierde {cheap.positions_lost}")
            extra = f"; en verde saldría P{normal.rejoin_pos}" if saved > 0 else ""
            text = (f"{'SC' if status == 'SC' else 'VSC'}: si {who} para ahora sale P{cheap.rejoin_pos} "
                    f"({lost}){extra}, con neumáticos nuevos frente a su {comp} de {d.tyre_age} vueltas; "
                    f"la parada cuesta ~{_n(cheap.loss, 0)} s.")
            if self._emit(state, out, CHEAP_STOP, "alta" if cheap.positions_lost <= 2 else "media", [d.number], text, (CHEAP_STOP, d.number, self._neutral_id), 10 ** 6, lap):
                n += 1
                self._cheap_count[lap] = n

    # ------------------------------------------------------------ weather
    def _weather(self, state: RaceState, out: List[Alert]) -> None:
        w = state.weather
        if self._wx_base is None or state.race_start is None:
            self._wx_base = (w.rainfall, w.track_temp)
            return
        base_rain, base_temp = self._wx_base
        if w.rainfall != base_rain:
            # require two consecutive readings to ignore single-sample flicker
            if self._wx_rain_pending == w.rainfall:
                self._wx_rain_pending = None
                self._wx_base = (w.rainfall, w.track_temp if w.track_temp is not None else base_temp)
                if w.rainfall:
                    self._emit(state, out, WEATHER, "alta", [], "Lluvia detectada en pista: atención a la "
                               "ventana para neumáticos de lluvia.", (WEATHER, "rain", state.lap_count), 3)
                else:
                    self._emit(state, out, WEATHER, "media", [], "Ha dejado de llover: la pista empezará a "
                               "secarse.", (WEATHER, "dry", state.lap_count), 3)
                return
            self._wx_rain_pending = w.rainfall
            return
        self._wx_rain_pending = None
        if w.track_temp is not None and base_temp is not None and abs(w.track_temp - base_temp) >= self.TEMP_DELTA:
            drop = w.track_temp < base_temp
            self._wx_base = (base_rain, w.track_temp)
            self._emit(state, out, WEATHER, "media" if drop and base_temp - w.track_temp >= 6 else "baja", [],
                       f"La temperatura de pista {'baja' if drop else 'sube'} de {_n(base_temp)} a "
                       f"{_n(w.track_temp)} °C: puede cambiar la degradación.", (WEATHER, "temp", state.lap_count), 3)

    # ------------------------------------------------------ race control
    _CAR = re.compile(r"(\d{1,2}) \(([A-Z]{3})\)")

    def _race_control(self, state: RaceState, e: ev.RaceControlMessage, out: List[Alert]) -> None:
        r = rc_alert(e)
        if r is None:
            return
        prio, text, cooldown_key = r
        drivers = [int(m.group(1)) for m in self._CAR.finditer(e.message.upper())]
        if e.driver and e.driver not in drivers:
            drivers.append(e.driver)
        lap = e.lap if e.lap is not None else state.lap_count
        self._emit(state, out, RACE_CONTROL, prio, drivers, text,
                   (RACE_CONTROL,) + cooldown_key, 2 if cooldown_key[0] == "yellow" else 10 ** 6, lap)


def tidy(msg: str) -> str:
    """Sentence-case an ALL-CAPS race-control message, keeping driver codes upper-case."""
    out = msg.capitalize()
    return re.sub(r"\(([a-z]{3})\)", lambda m: "(" + m.group(1).upper() + ")", out)


def rc_alert(e: ev.RaceControlMessage) -> Optional[Tuple[str, str, tuple]]:
    """(priority, Spanish text, dedupe key tail) for a race-control message worth showing, else None."""
    m = e.message.upper()
    flag = (e.flag or "").upper()
    sector = re.search(r"SECTOR (\d+)", m)
    sec = f" en el sector {sector.group(1)}" if sector else ""
    es = rc_text_es(e)
    shown = es.rstrip(".") if es else tidy(e.message)
    for lead in ("Sanción: ", "Investigación abierta: ", "Incidente anotado por los comisarios: ",
                 "Comisarios: sin más investigación. ", "Bandera blanquinegra: "):
        if shown.startswith(lead):  # the alert prefix already says it
            shown = shown[len(lead):]
    if e.category == "Flag":
        if flag == "RED":
            return "alta", "Bandera roja: carrera detenida.", ("red", e.ts)
        if flag in ("YELLOW", "DOUBLE YELLOW"):
            kind = "doble amarilla" if flag == "DOUBLE YELLOW" else "amarilla"
            return ("media" if flag == "DOUBLE YELLOW" else "baja",
                    f"Bandera {kind}{sec or ' en pista'}.", ("yellow", flag, sector.group(1) if sector else ""))
        if flag == "BLACK AND WHITE":
            return "media", (es if es else f"Bandera blanquinegra (aviso de conducta): {shown}."), ("bw", e.ts)
        if flag == "BLACK":
            return "alta", f"Bandera negra: {shown}.", ("black", e.ts)
        if flag == "CHEQUERED":
            return "baja", "Bandera a cuadros: fin de la carrera.", ("chequered",)
        return None
    if e.category == "SafetyCar":
        if "DEPLOYED" in m:
            return None  # announced by the track-status rule, with the pit-stop cost
        if "IN THIS LAP" in m:
            return "media", "El Safety Car entra a boxes esta vuelta: reinicio inminente.", ("sc_in", e.ts)
        if "ENDING" in m:
            return "media", "El VSC termina: prepárate para reanudar el ritmo.", ("vsc_end", e.ts)
        return "baja", f"Safety Car: {shown}.", ("sc", e.message, e.ts)
    if "TRACK LIMITS" in m and "DELETED" in m:
        return None
    if "NO FURTHER" in m or "NO INVESTIGATION" in m:
        return "baja", f"Comisarios: sin más investigación. {shown}.", ("nfi", e.message, e.ts)
    if "PENALTY" in m:
        return "alta", f"Sanción: {shown}.", ("pen", e.message, e.ts)
    if "INVESTIGATION" in m or "INVESTIGATED" in m:
        return "media", f"Investigación abierta: {shown}.", ("inv", e.message, e.ts)
    if "NOTED" in m:
        return "baja", f"Incidente anotado por los comisarios: {shown}.", ("noted", e.message, e.ts)
    if e.category == "CarEvent":
        if "STOPPED" in m:
            return "media", f"Coche parado: {shown}.", ("stopped", e.message, e.ts)
        if "SPUN" in m:
            return "baja", f"Trompo: {shown}.", ("spun", e.message, e.ts)
    return None


_REASONS_ES = (
    ("CAUSING A COLLISION", "causar una colisión"),
    ("LEAVING THE TRACK AND GAINING AN ADVANTAGE", "salirse de pista y ganar ventaja"),
    ("REJOINING UNSAFELY", "reincorporación peligrosa"),
    ("UNSAFE RELEASE", "salida de boxes peligrosa"),
    ("UNSAFE CONDITION", "coche en condición insegura"),
    ("FALSE START", "salida en falso"),
    ("INCORRECT STARTING LOCATION", "posición de salida incorrecta"),
    ("WEAVING ON STRAIGHT", "zigzagueo en recta"),
    ("TRACK LIMITS", "límites de pista"),
    ("SPEEDING IN THE PIT LANE", "exceso de velocidad en el pit lane"),
    ("FAILING TO FOLLOW RACE DIRECTOR", "no seguir las instrucciones del director de carrera"),
    ("IMPEDING", "obstruir a otro piloto"),
    ("DRIVING UNNECESSARILY SLOWLY", "conducir innecesariamente lento"),
)


def _cars_es(m: str) -> str:
    cars = [f"{code} ({num})" for num, code in re.findall(r"(\d{1,2}) \(([A-Z]{3})\)", m)]
    return cars[0] if len(cars) == 1 else (", ".join(cars[:-1]) + " y " + cars[-1] if cars else "")


def _incident_es(m: str) -> str:
    """Spanish description of an 'INCIDENT INVOLVING CAR(S) ...' steward message (no verdict)."""
    where = re.search(r"TURN (\d+)", m)
    cars = _cars_es(re.sub(r"^.*?INVOLVING", "", m))
    reason = next((es for en, es in _REASONS_ES if en in m), "")
    out = "Incidente" + (f" en la curva {where.group(1)}" if where else "")
    if "PIT LANE INCIDENT" in m:
        out = "Incidente en el pit lane"
    out += f" con {cars}" if cars else ""
    return out + (f" ({reason})" if reason else "")


def rc_text_es(e: ev.RaceControlMessage) -> Optional[str]:
    """Spanish rendering of a raw FIA race-control message, or None when no rule applies."""
    m = e.message.upper().strip()
    flag = (e.flag or "").upper()
    sector = re.search(r"SECTOR (\d+)", m)
    sec = f" en el sector {sector.group(1)}" if sector else ""
    car = re.search(r"CAR (\d{1,2}) \(([A-Z]{3})\)", m)
    who = f"{car.group(2)} ({car.group(1)})" if car else ""
    if "TRACK SURFACE" in m and "SLIPPERY" in m:
        return f"Pista resbaladiza{sec}."
    if m.startswith("CLEAR") or m == "TRACK CLEAR":
        return f"Vía libre{sec}."
    if "PIT EXIT" in m and ("GREEN" in m or "OPEN" in m):
        return "Luz verde: salida de boxes abierta."
    if "PIT EXIT" in m and ("RED" in m or "CLOSED" in m):
        return "Salida de boxes cerrada."
    if "SESSION" in m and "STARTED" in m:
        return "La sesión ha comenzado."
    if "SESSION" in m and "FINISHED" in m or "SESSION ENDED" in m:
        return "La sesión ha terminado."
    if m.startswith("DRS ENABLED"):
        return "DRS habilitado."
    if m.startswith("DRS DISABLED"):
        return "DRS deshabilitado."
    if "VIRTUAL SAFETY CAR" in m or m.startswith("VSC"):
        if "DEPLOYED" in m:
            return "Virtual Safety Car desplegado."
        if "ENDING" in m:
            return "El Virtual Safety Car termina."
    if "SAFETY CAR" in m:
        if "DEPLOYED" in m:
            return "Safety Car desplegado."
        if "IN THIS LAP" in m:
            return "El Safety Car entra a boxes esta vuelta."
        if "ENDING" in m:
            return "El Safety Car termina."
    # Chequered first: "CHEQUERED FLAG" contains the substring "RED FLAG".
    if "CHEQUERED" in m or flag == "CHEQUERED":
        return "Bandera a cuadros."
    if "RED FLAG" in m or flag == "RED":
        return "Bandera roja."
    if "NORMAL GRIP" in m:
        return "Condiciones de agarre normales."
    if "RECOVERY VEHICLE" in m:
        turn = re.search(r"TURN (\d+)", m)
        return f"Vehículo de recuperación en pista{(' en la curva ' + turn.group(1)) if turn else ''}."
    if "BLACK AND WHITE" in m:
        return f"Bandera blanquinegra{(' para ' + who) if who else ''}: aviso por límites de pista." if "TRACK LIMITS" in m else f"Bandera blanquinegra{(' para ' + who) if who else ''}."
    if "TRACK LIMITS" in m and "DELETED" in m:
        return f"Vuelta anulada por exceder los límites de pista{(' para ' + who) if who else ''}."
    if "TRACK LIMITS" in m:
        turn = re.search(r"TURN (\d+)", m)
        return f"Aviso por límites de pista{(' para ' + who) if who else ''}{(' en la curva ' + turn.group(1)) if turn else ''}."
    if "DELETED" in m:
        return f"Tiempo anulado{(' para ' + who) if who else ''}."
    if "BLUE FLAG" in m or flag == "BLUE":
        return f"Bandera azul{(' para ' + who) if who else ''}."
    if "PIT ENTRY" in m and ("CLOSED" in m or "RED" in m):
        return "Entrada a boxes cerrada."
    if "PIT ENTRY" in m and ("OPEN" in m or "GREEN" in m):
        return "Entrada a boxes abierta."
    if "PIT LANE" in m and "ACCESS" in m:
        return "Todos los pases autorizados pueden acceder al pit lane."
    if "WET TRACK" in m:
        return f"Pista mojada{sec}."
    if "DRY TRACK" in m or m.startswith("TRACK DRY"):
        return f"Pista seca{sec}."
    if "TRACK SURFACE" in m:
        return f"Estado de la pista modificado{sec}."
    if "RISK OF RAIN" in m:
        pct = re.search(r"(\d+)\s*%", m)
        return f"Riesgo de lluvia{(': ' + pct.group(1) + ' %') if pct else ''}."
    if m.startswith("OVERTAKE ENABLED"):
        return "Modo adelantamiento habilitado."
    if m.startswith("OVERTAKE DISABLED"):
        return "Modo adelantamiento deshabilitado."
    if m == "RACE START" or m.startswith("RACE START"):
        return "Salida de la carrera."
    if "MEDICAL CAR" in m:
        return "Coche médico en pista."
    if "MARSHALS ON TRACK" in m:
        turn = re.search(r"TURN (\d+)", m)
        return f"Comisarios en pista{(' en la curva ' + turn.group(1)) if turn else ''}."
    if "OVERTAKE THE SAFETY CAR" in m:
        return "Los coches doblados pueden adelantar al Safety Car."
    if "PENALTY" in m:
        secs = re.search(r"(\d+) SECOND", m)
        if "SERVED" in m:
            return f"Sanción cumplida{(' por ' + who) if who else ''}."
        kind = ("de drive-through" if "DRIVE THROUGH" in m else "de stop-and-go" if "STOP/GO" in m or "STOP AND GO" in m
                else f"de {secs.group(1)} segundos" if secs else "")
        if kind:
            return f"Sanción {kind}{(' para ' + who) if who else ''}."
        return f"Sanción: {tidy(e.message)}."
    if "INCIDENT" in m and ("NO FURTHER" in m or "NO INVESTIGATION" in m):
        return f"Comisarios: sin más investigación. {_incident_es(m)}."
    if "NO FURTHER" in m or "NO INVESTIGATION" in m:
        return "Comisarios: sin más investigación."
    if "INCIDENT" in m and "AFTER THE RACE" in m:
        return f"Comisarios: se investigará tras la carrera. {_incident_es(m)}."
    if "INCIDENT" in m and ("UNDER INVESTIGATION" in m or "INVESTIGATED" in m):
        return f"Investigación abierta: {_incident_es(m)}."
    if "INCIDENT" in m and "NOTED" in m:
        return f"Incidente anotado por los comisarios: {_incident_es(m)}."
    if "INVESTIGATION" in m or "INVESTIGATED" in m:
        return f"Investigación abierta: {tidy(e.message)}."
    if "NOTED" in m:
        return f"Incidente anotado por los comisarios: {tidy(e.message)}."
    if m.startswith("DOUBLE YELLOW"):
        return f"Bandera doble amarilla{sec or ' en pista'}."
    if m.startswith("YELLOW"):
        return f"Bandera amarilla{sec or ' en pista'}."
    if flag in ("YELLOW", "DOUBLE YELLOW"):
        return f"Bandera {'doble amarilla' if flag == 'DOUBLE YELLOW' else 'amarilla'}{sec or ' en pista'}."
    return None


RC_CATEGORY_ES = {"Flag": "Bandera", "SafetyCar": "Safety Car", "SessionStatus": "Estado de sesión",
                  "Drs": "DRS", "CarEvent": "Coche", "Other": "Otro"}
RC_FLAG_ES = {"RED": "roja", "YELLOW": "amarilla", "DOUBLE YELLOW": "doble amarilla", "GREEN": "verde",
              "CLEAR": "libre", "BLUE": "azul", "CHEQUERED": "cuadros", "BLACK AND WHITE": "blanquinegra",
              "BLACK": "negra"}
