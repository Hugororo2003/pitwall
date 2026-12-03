"""Alert engine: synthetic rule tests + integration over the Bahrain 2024 fixture."""
from datetime import timedelta

import pytest
from backend.alerts.engine import AlertEngine, rc_alert
from backend.alerts.models import (CHEAP_STOP, CLOSING, PIT_WINDOW, TRACK_STATUS, UNDERCUT, WEATHER, Alert,
                                   bump)
from backend.feed import events as ev
from backend.state.race_state import RaceState
from backend.strategy.pit_loss import estimate_pit_loss
from backend.tests.synth import T0, add_driver, make_state

LATER = T0 + timedelta(seconds=900)


def _lap_event(state, driver=1, lap=None):
    lap = lap or state.drivers[driver].completed_laps
    return ev.LapCompleted(ts=LATER, driver=driver, lap_number=lap, lap_time=95.0)


# ----------------------------------------------------------------- helpers
def test_bump():
    assert (bump("baja"), bump("media"), bump("alta")) == ("media", "alta", "alta")


def test_rc_alert_translation_and_filtering():
    def rc(cat, flag, msg, scope=None):
        return ev.RaceControlMessage(ts=LATER, category=cat, flag=flag, scope=scope, message=msg)
    assert rc_alert(rc("Flag", "RED", "RED FLAG"))[0] == "alta"
    prio, text, _ = rc_alert(rc("Flag", "DOUBLE YELLOW", "DOUBLE YELLOW IN TRACK SECTOR 2", "Sector"))
    assert prio == "media" and "sector 2" in text
    assert rc_alert(rc("Flag", "BLUE", "WAVED BLUE FLAG FOR CAR 1 (VER)")) is None
    assert rc_alert(rc("Other", None, "CAR 4 (NOR) TIME 1:37.787 DELETED - TRACK LIMITS AT TURN 15")) is None
    assert rc_alert(rc("Other", None, "FIA STEWARDS: 5 SECOND TIME PENALTY FOR CAR 4 (NOR)"))[0] == "alta"
    assert rc_alert(rc("Other", None, "INCIDENT INVOLVING CAR 1 (VER) UNDER INVESTIGATION"))[0] == "media"
    assert rc_alert(rc("SafetyCar", None, "SAFETY CAR DEPLOYED")) is None   # handled by the status rule


# ------------------------------------------------------------------- rules
def _race(**kw):
    s = make_state(**kw)
    s.lap_count = 15
    return s


def test_pit_window_alert_once_then_cooldown():
    s = _race()
    add_driver(s, 1, 1, None, None, compound="MEDIUM", age=16, completed=15, stops=0)
    add_driver(s, 2, 2, 30.0, 30.0, compound="MEDIUM", age=16, completed=15)
    add_driver(s, 3, 3, 60.0, 30.0, compound="MEDIUM", age=16, completed=15)   # big gaps: stops cost no places
    eng = AlertEngine()
    out = eng.process(s, _lap_event(s))
    w = [a for a in out if a.type == PIT_WINDOW]
    assert [a.drivers[0] for a in w] == [1, 2]
    assert "Ventana de parada" in w[0].text and "P" in w[0].text
    for d in s.drivers.values():
        d.completed_laps += 1
    again = eng.process(s, _lap_event(s))
    assert not [a for a in again if a.type == PIT_WINDOW and a.drivers[0] in (1, 2)]   # cooldown (3 was capped, so it follows)


def test_no_pit_window_with_fresh_tyres():
    s = _race()
    add_driver(s, 1, 1, None, None, age=4, completed=15)
    add_driver(s, 2, 2, 60.0, 60.0, age=4, completed=15)
    assert not [a for a in AlertEngine().process(s, _lap_event(s)) if a.type == PIT_WINDOW]


def test_undercut_alert_and_favourite_priority():
    s = _race()
    add_driver(s, 1, 1, None, None, compound="MEDIUM", age=15, completed=15)
    add_driver(s, 2, 2, 1.2, 1.2, compound="MEDIUM", age=16, completed=15)
    out = AlertEngine().process(s, _lap_event(s))
    u = [a for a in out if a.type == UNDERCUT]
    assert len(u) == 1 and u[0].drivers == [2, 1] and u[0].priority == "media"
    out2 = AlertEngine(favourites=[1]).process(s, _lap_event(s))
    assert [a for a in out2 if a.type == UNDERCUT][0].priority == "alta"


def test_only_favourites_filter():
    s = _race()
    add_driver(s, 1, 1, None, None, compound="MEDIUM", age=15, completed=15)
    add_driver(s, 2, 2, 1.2, 1.2, compound="MEDIUM", age=16, completed=15)
    add_driver(s, 3, 3, 30.0, 28.8, compound="MEDIUM", age=16, completed=15)
    add_driver(s, 4, 4, 31.0, 1.0, compound="MEDIUM", age=17, completed=15)
    eng = AlertEngine(favourites=[4], only_favourites=True)
    out = eng.process(s, _lap_event(s))
    assert out and all(4 in a.drivers for a in out if a.drivers)


def test_closing_alert_after_three_laps():
    s = _race()
    a = add_driver(s, 1, 1, None, None, age=6, completed=10)
    b = add_driver(s, 2, 2, 3.0, 3.0, age=6, completed=10)
    eng = AlertEngine()
    got = []
    for lap, itv in [(10, 3.0), (11, 2.6), (12, 2.2)]:
        a.completed_laps = b.completed_laps = lap
        b.interval = itv
        got += eng.process(s, _lap_event(s, 2, lap))
    c = [x for x in got if x.type == CLOSING]
    assert len(c) == 1 and "recorta 0,4 s por vuelta" in c[0].text and "3 vueltas" in c[0].text


def test_safety_car_cheap_stop_alerts():
    s = _race()
    add_driver(s, 1, 1, None, None, compound="MEDIUM", age=16, completed=15)
    add_driver(s, 2, 2, 6.0, 6.0, compound="MEDIUM", age=16, completed=15)
    add_driver(s, 3, 3, 14.0, 8.0, compound="MEDIUM", age=16, completed=15)
    add_driver(s, 4, 4, 21.0, 7.0, compound="MEDIUM", age=16, completed=15)
    s.track_status = "SC"
    eng = AlertEngine()
    out = eng.process(s, ev.TrackStatusUpdate(ts=LATER, status="SC"))
    kinds = [a.type for a in out]
    assert TRACK_STATUS in kinds and CHEAP_STOP in kinds
    top = next(a for a in out if a.type == TRACK_STATUS)
    assert top.priority == "alta" and "Safety Car" in top.text and "~11 s en vez de ~22 s" in top.text
    again = eng.process(s, _lap_event(s))   # same neutralisation: each driver alerted once only
    assert not [a for a in again if a.type == CHEAP_STOP and a.drivers[0] in [x.drivers[0] for x in out if x.type == CHEAP_STOP]]


def test_weather_rain_needs_two_readings_and_track_temp_drop():
    s = _race()
    eng = AlertEngine()
    w = lambda **k: ev.WeatherUpdate(ts=LATER, **k)
    s.weather.rainfall, s.weather.track_temp = False, 35.0
    assert eng.process(s, w(rainfall=False, track_temp=35.0)) == []        # baseline
    s.weather.rainfall = True
    assert eng.process(s, w(rainfall=True, track_temp=35.0)) == []         # first reading: pending
    out = eng.process(s, w(rainfall=True, track_temp=35.0))
    assert len(out) == 1 and out[0].type == WEATHER and out[0].priority == "alta"
    s.weather.track_temp = 28.0
    out = eng.process(s, w(rainfall=True, track_temp=28.0))
    assert len(out) == 1 and "baja" in out[0].text and out[0].priority == "media"


def test_alert_ids_unique_and_history_bounded():
    eng = AlertEngine(history_size=3)
    s = _race()
    for i in range(6):
        eng._emit(s, [], "x", "baja", [], f"t{i}")
    assert eng._next_id == 7
    a = Alert(id="a1", type="x", priority="baja")
    assert a.drivers == [] and a.timestamp is None


# -------------------------------------------------------------- integration
def _run(events):
    state, eng, alerts = RaceState(), AlertEngine(), []
    state.total_laps = 57
    for e in events:
        state.apply(e)
        alerts.extend(eng.process(state, e))
    return state, eng, alerts


def test_bahrain_replay_alerts(events):
    state, eng, alerts = _run(events)
    pl = estimate_pit_loss(state)
    assert 18.0 <= pl.seconds <= 28.0 and pl.source == "session" and pl.samples >= 30
    assert alerts
    types = {a.type for a in alerts}
    assert {PIT_WINDOW, UNDERCUT, CLOSING} <= types
    assert all(a.priority in ("alta", "media", "baja") and a.text and a.timestamp for a in alerts)
    # unique ids, and not spammy overall
    assert len({a.id for a in alerts}) == len(alerts)
    assert len(alerts) <= 90
    per_lap = {}
    for a in alerts:
        per_lap[a.lap] = per_lap.get(a.lap, 0) + 1
    assert max(per_lap.values()) <= 10
    # same alert never raised on consecutive laps
    by_key = {}
    for a in alerts:
        by_key.setdefault((a.type, a.text), []).append(a.lap)
    for key, laps in by_key.items():
        assert all(b - a >= 2 for a, b in zip(laps, laps[1:])), key
    # pit windows exist in the real stop windows (stops happen on laps ~10-18 and ~28-44)
    pw = [a.lap for a in alerts if a.type == PIT_WINDOW]
    assert pw and all(10 <= lap <= 45 for lap in pw)
    assert any(a.type == "direccion_carrera" for a in alerts)
    assert not any(a.type == CHEAP_STOP for a in alerts)      # no SC / VSC in this race


def test_bahrain_replay_only_favourites(events):
    state, eng, alerts = RaceState(), AlertEngine(favourites=[1], only_favourites=True), []
    for e in events:
        state.apply(e)
        alerts.extend(eng.process(state, e))
    assert alerts and all((not a.drivers) or 1 in a.drivers for a in alerts)


# --------------------------------------------------- SC projections / restart noise
def _sc_field():
    s = _race()
    add_driver(s, 1, 1, None, None, compound="MEDIUM", age=8, completed=15, code="AAA")
    add_driver(s, 2, 2, 3.0, 3.0, compound="MEDIUM", age=8, completed=15, code="BBB")
    add_driver(s, 3, 3, 6.0, 3.0, compound="HARD", age=20, completed=15, code="CCC")
    add_driver(s, 4, 4, 9.0, 3.0, compound="MEDIUM", age=8, completed=15, code="DDD")
    add_driver(s, 5, 5, 40.0, 31.0, compound="MEDIUM", age=8, completed=15, code="EEE")
    s.track_status = "SC"
    return s


def test_sc_per_driver_projection_text_and_cap():
    s = _sc_field()
    eng = AlertEngine()
    out = eng.process(s, ev.TrackStatusUpdate(ts=LATER, status="SC"))
    cheap = [a for a in out if a.type == CHEAP_STOP]
    assert 1 <= len(cheap) <= 4
    t = cheap[0].text
    assert t.startswith("SC: si ") and " para ahora sale P" in t and "neumáticos nuevos" in t
    again = eng.process(s, _lap_event(s))      # same lap: shared cap, nobody repeated
    assert len(cheap) + len([a for a in again if a.type == CHEAP_STOP]) <= 4
    assert len({a.drivers[0] for a in cheap + again if a.type == CHEAP_STOP}) == len(
        [a for a in cheap + again if a.type == CHEAP_STOP])


def test_sc_favourites_only_get_projections():
    s = _sc_field()
    out = AlertEngine(favourites=[3]).process(s, ev.TrackStatusUpdate(ts=LATER, status="SC"))
    assert [a.drivers for a in out if a.type == CHEAP_STOP] == [[3]]


def test_gap_tracker_ignores_sc_and_restart_laps():
    from backend.strategy.gaps import GapTracker, SETTLE_LAPS
    s = _race()
    a = add_driver(s, 1, 1, None, None, completed=10)
    b = add_driver(s, 2, 2, 3.0, 3.0, completed=10)
    t = GapTracker()

    def lap(n, itv):
        a.completed_laps = b.completed_laps = n
        b.interval = itv
        t.update(s)

    lap(10, 3.0)
    lap(11, 2.8)
    s.track_status = "SC"
    lap(12, 1.0)
    lap(13, 0.9)
    s.track_status = "GREEN"
    lap(14, 1.6)        # restart laps: bunched gaps that re-open look like fast "closing"
    lap(15, 1.2)
    assert t.settling and t.closing(s) == []
    lap(14 + SETTLE_LAPS, 1.3)     # still the 2nd settling lap (14 = first green lap)
    assert t.settling
    lap(15 + SETTLE_LAPS, 1.3)
    lap(16 + SETTLE_LAPS, 1.3)
    lap(17 + SETTLE_LAPS, 1.3)
    assert not t.settling
    assert len(t.closing(s)) == 1
    assert [x for x in t.closing(s)][0].rate == pytest.approx(0.0, abs=1e-6)


def test_engine_silent_on_closing_and_undercut_after_restart():
    s = _race()
    a = add_driver(s, 1, 1, None, None, compound="MEDIUM", age=15, completed=15)
    b = add_driver(s, 2, 2, 1.2, 1.2, compound="MEDIUM", age=16, completed=15)
    eng = AlertEngine()
    s.track_status = "SC"
    eng.process(s, ev.TrackStatusUpdate(ts=LATER, status="SC"))
    s.track_status = "GREEN"
    eng.process(s, ev.TrackStatusUpdate(ts=LATER, status="GREEN"))
    for n in (16, 17):
        a.completed_laps = b.completed_laps = n
        out = eng.process(s, _lap_event(s, 1, n))
        assert not [x for x in out if x.type in (UNDERCUT, CLOSING, PIT_WINDOW)]


def _rcm(cat, msg, flag=None):
    return ev.RaceControlMessage(ts=T0, category=cat, flag=flag, message=msg)


@pytest.mark.parametrize("cat,msg,flag,expected", [
    ("Other", "TRACK SURFACE SLIPPERY IN TRACK SECTOR 2", None, "Pista resbaladiza en el sector 2."),
    ("Flag", "CLEAR IN TRACK SECTOR 2", "CLEAR", "Vía libre en el sector 2."),
    ("Other", "GREEN LIGHT - PIT EXIT OPEN", None, "Luz verde: salida de boxes abierta."),
    ("SessionStatus", "SESSION STARTED", None, "La sesión ha comenzado."),
    ("Drs", "DRS ENABLED", None, "DRS habilitado."),
    ("SafetyCar", "VIRTUAL SAFETY CAR ENDING", None, "El Virtual Safety Car termina."),
    ("Flag", "WAVED BLUE FLAG FOR CAR 1 (VER)", "BLUE", "Bandera azul para VER (1)."),
    ("Flag", "CHEQUERED FLAG", "CHEQUERED", "Bandera a cuadros."),
    ("Flag", "RED FLAG", "RED", "Bandera roja."),
])
def test_rc_text_es(cat, msg, flag, expected):
    from backend.alerts.engine import rc_text_es
    assert rc_text_es(_rcm(cat, msg, flag)) == expected


def test_rc_text_es_unknown_is_none():
    from backend.alerts.engine import rc_text_es
    assert rc_text_es(_rcm("Other", "SOMETHING UNHEARD OF")) is None
