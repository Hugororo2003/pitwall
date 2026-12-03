"""Unit tests for backend/strategy with small synthetic data."""
import pytest

from backend.strategy import gaps, pace, pit_loss, projection, undercut
from backend.tests.synth import add_driver, lap_rec, make_state


# ------------------------------------------------------------------ pit loss
def test_pit_loss_fallback_and_default():
    s = make_state("Imola")
    e = pit_loss.estimate_pit_loss(s)
    assert (e.seconds, e.source, e.samples) == (27.0, "fallback", 0)
    s2 = make_state("Nowhere")
    assert pit_loss.estimate_pit_loss(s2).seconds == pit_loss.DEFAULT_PIT_LOSS
    assert pit_loss.estimate_pit_loss(s2).source == "default"


def _stopper(s, no, in_lap=10, loss=21.0, base=95.0):
    d = add_driver(s, no, no, 0.0, completed=14, times=None)
    for n in range(5, 16):
        if n == in_lap:
            d.laps[n] = lap_rec(n, base + loss * 0.4, 20, pit_in=True)
        elif n == in_lap + 1:
            d.laps[n] = lap_rec(n, base + loss * 0.6, 1, pit_out=True)
        else:
            d.laps[n] = lap_rec(n, base, n)
    return d


def test_pit_loss_from_session_stops():
    s = make_state("Nowhere")
    for no in (1, 2, 3):
        _stopper(s, no, loss=21.0)
    assert pit_loss.stop_samples(s) == pytest.approx([21.0] * 3)
    e = pit_loss.estimate_pit_loss(s)
    assert e.source == "session" and e.seconds == pytest.approx(21.0, abs=0.1)
    s1 = make_state("Nowhere")
    _stopper(s1, 1, loss=21.0)
    e1 = pit_loss.estimate_pit_loss(s1)  # one stop: blended with the 22 s default
    assert e1.source == "mixed" and 21.0 <= e1.seconds <= 22.0


def test_pit_loss_ignores_stops_under_non_green():
    s = make_state("Nowhere")
    d = _stopper(s, 1)
    d.laps[10].track_status = "SC"
    assert pit_loss.stop_samples(s) == []


# ---------------------------------------------------------------------- pace
def _stint(s, times, start_age=1, **kw):
    d = add_driver(s, 1, 1, 0.0, completed=len(times) + 1, age=len(times) + 1)
    for i, t in enumerate(times):
        n = i + 2
        d.laps[n] = lap_rec(n, t, start_age + i + 1, **kw)
    return d


def test_clean_laps_filter():
    s = make_state()
    d = _stint(s, [95.0] * 8)
    d.laps[4].pit_in = True
    d.laps[5].track_status = "SC"
    d.laps[6].lap_time = 120.0           # outlier > 107 %
    d.laps[7].track_status = "YELLOW"
    d.laps[1] = lap_rec(1, 99.0, 1)      # lap 1 never clean
    nums = [r.lap_number for r in pace.clean_laps(d)]
    assert nums == [2, 3, 8, 9]


def test_stint_fit_recovers_slope():
    s = make_state()
    d = _stint(s, [90.0 + 0.1 * i for i in range(12)])
    p = pace.stint_pace(d)
    assert p.slope == pytest.approx(0.1, abs=1e-6)
    assert p.degradation == pytest.approx(0.1 + pace.FUEL_CORRECTION)
    assert not p.cliff
    assert p.current_pace == pytest.approx(90.0 + 0.1 * 12, abs=0.2)


def test_few_laps_no_slope():
    s = make_state()
    p = pace.stint_pace(_stint(s, [90.0, 90.1, 90.2]))
    assert p.slope is None and p.current_pace == pytest.approx(90.1)


def test_cliff_detected():
    s = make_state()
    base = [90.0 + 0.05 * i for i in range(11)]
    d = _stint(s, base + [base[-1] + 1.5, base[-1] + 2.0])
    p = pace.stint_pace(d)
    assert p.cliff and p.cliff_delta > 1.0
    d2 = _stint(make_state(), base + [base[-1] + 1.5, base[-1] + 0.05])   # one slow lap only
    assert not pace.stint_pace(d2).cliff


def test_degradation_rate_defaults_and_clamp():
    assert pace.degradation_rate(None, "SOFT") == pace.DEFAULT_DEG["SOFT"]
    p = pace.StintPace(1, 1, "SOFT", 8, 90.0, 0.9, 0.9)
    assert pace.degradation_rate(p, "SOFT") == 0.25


# ---------------------------------------------------------------- projection
def _field(s):
    add_driver(s, 1, 1, None, None)
    add_driver(s, 2, 2, 5.0, 5.0)
    add_driver(s, 3, 3, 12.0, 7.0)
    add_driver(s, 4, 4, 20.0, 8.0)
    add_driver(s, 5, 5, 40.0, 20.0)
    add_driver(s, 6, 6, "+1 LAP", None)


def test_projection_green():
    s = make_state()
    _field(s)
    pr = projection.project_pit(s, 2, 22.0)   # new gap 27 s: behind car 4 (20), ahead of car 5 (40)
    assert (pr.rejoin_pos, pr.positions_lost) == (4, 2)
    assert pr.car_ahead == 4 and pr.gap_ahead == pytest.approx(7.0)
    assert pr.car_behind == 5 and pr.gap_behind == pytest.approx(13.0)


def test_projection_leader_and_lapped_behind():
    s = make_state()
    _field(s)
    pr = projection.project_pit(s, 1, 50.0)   # gap 50: behind car 5 (40), ahead of the lapped car
    assert pr.rejoin_pos == 5 and pr.car_behind == 6 and pr.gap_behind is None
    assert projection.project_pit(s, 6, 22.0) is None   # lapped driver: no time gap


def test_projection_safety_car_cheaper():
    s = make_state()
    _field(s)
    s.track_status = "SC"
    pr = projection.project_pit(s, 2, 22.0)   # loss 11 s -> gap 16: behind car 3 (12), ahead of car 4 (20)
    assert pr.loss == pytest.approx(11.0) and pr.rejoin_pos == 3
    s.track_status = "VSC"
    assert projection.project_pit(s, 2, 22.0).loss == pytest.approx(22.0 * projection.VSC_FACTOR)
    assert projection.effective_pit_loss(20.0, "GREEN") == 20.0


# ----------------------------------------------------------------------- gaps
def test_closing_rate_and_laps_to_catch():
    samples = [(1, 3.0), (2, 2.6), (3, 2.2), (4, 1.8)]
    assert gaps.closing_rate(samples) == pytest.approx(0.4)
    assert gaps.closing_rate(samples[:2]) is None
    assert gaps.laps_to_catch(1.8, 0.4) == pytest.approx(2.0)
    assert gaps.laps_to_catch(0.8, 0.0) == 0.0
    assert gaps.laps_to_catch(2.0, -0.1) is None
    assert gaps.laps_to_catch(20.0, 0.2) is None              # too far away
    assert gaps.closing_rate([(1, 8.0), (2, 2.0), (3, 1.5)]) is None   # disturbed gap (pit stop)


def test_gap_tracker_resets_when_car_ahead_pits():
    s = make_state()
    a = add_driver(s, 1, 1, None, None, completed=10)
    b = add_driver(s, 2, 2, 3.0, 3.0, completed=10)
    t = gaps.GapTracker()
    for lap, itv in [(10, 3.0), (11, 2.6), (12, 2.2)]:
        a.completed_laps = b.completed_laps = lap
        b.interval = itv
        t.update(s)
    c = t.closing(s)
    assert len(c) == 1 and c[0].rate == pytest.approx(0.4) and c[0].laps_to_catch == pytest.approx(3.0)
    a.pit_stops = 1                      # car ahead pits: history discarded
    a.completed_laps = b.completed_laps = 13
    t.update(s)
    assert t.closing(s) == []


# ------------------------------------------------------------------- undercut
def test_undercut_threat():
    s = make_state()
    add_driver(s, 1, 1, None, None, compound="MEDIUM", age=14)
    add_driver(s, 2, 2, 1.2, 1.2, compound="MEDIUM", age=15)       # behind, older tyres, 1.2 s
    add_driver(s, 3, 3, 30.0, 28.8, compound="MEDIUM", age=15)
    th = undercut.undercut_threats(s, 22.0)
    assert [(t.attacker, t.defender) for t in th] == [(2, 1)]
    assert th[0].gain > 1.2 and th[0].margin > 0


def test_undercut_not_when_gap_big_or_tyres_young_or_fresher():
    s = make_state()
    add_driver(s, 1, 1, None, None, age=14)
    add_driver(s, 2, 2, 4.5, 4.5, age=15)          # gap larger than the achievable gain
    assert undercut.undercut_threats(s, 22.0) == []
    s2 = make_state()
    add_driver(s2, 1, 1, None, None, age=14)
    add_driver(s2, 2, 2, 1.0, 1.0, age=5)          # young tyres
    assert undercut.undercut_threats(s2, 22.0) == []
    s3 = make_state()
    add_driver(s3, 1, 1, None, None, age=20)
    add_driver(s3, 2, 2, 1.0, 1.0, age=15)         # attacker fresher than defender
    assert undercut.undercut_threats(s3, 22.0) == []
