"""Unit tests: track status derivation, lap track-status tagging, replay pacing."""
import asyncio
import time
from datetime import datetime, timedelta, timezone

from backend.feed import events as ev
from backend.feed.convert import derive_track_status
from backend.feed.replay import ReplayEngine, parse_speed
from backend.state.race_state import RaceState

T0 = datetime(2024, 3, 2, 15, 0, 0, tzinfo=timezone.utc)


def t(s):
    return T0 + timedelta(seconds=s)


def rc(category, flag, scope, message):
    return ev.RaceControlMessage(ts=T0, category=category, flag=flag, scope=scope, message=message)


def test_track_status_derivation_real_messages():
    # message texts taken from 2024 China GP / Monaco GP / Australian GP race control
    cases = [
        (rc("SafetyCar", None, None, "VIRTUAL SAFETY CAR DEPLOYED"), "VSC"),
        (rc("SafetyCar", None, None, "SAFETY CAR DEPLOYED"), "SC"),
        (rc("SafetyCar", None, None, "SAFETY CAR IN THIS LAP"), None),
        (rc("SafetyCar", None, None, "VIRTUAL SAFETY CAR ENDING"), None),
        (rc("Flag", "CLEAR", "Track", "TRACK CLEAR"), "GREEN"),
        (rc("Flag", "RED", "Track", "RED FLAG"), "RED"),
        (rc("Flag", "GREEN", "Track", "GREEN LIGHT - PIT EXIT OPEN"), "GREEN"),
        (rc("Flag", "YELLOW", "Sector", "YELLOW IN TRACK SECTOR 4"), None),
        (rc("Flag", "CHEQUERED", "Track", "CHEQUERED FLAG"), None),
    ]
    for msg, want in cases:
        assert derive_track_status(msg, "GREEN") == want, msg.message


def test_lap_tagged_with_worst_status_and_pit_flags():
    s = RaceState()
    s.apply(ev.StintUpdate(ts=t(0), driver=1, stint_number=1, compound="SOFT", lap_start=1, tyre_age_at_start=2))
    s.apply(ev.LapStarted(ts=t(0), driver=1, lap_number=1))
    s.apply(ev.TrackStatusUpdate(ts=t(30), status="SC"))
    s.apply(ev.TrackStatusUpdate(ts=t(60), status="GREEN"))
    s.apply(ev.LapCompleted(ts=t(90), driver=1, lap_number=1, lap_time=90.0, is_pit_in_lap=True))
    s.apply(ev.LapStarted(ts=t(90), driver=1, lap_number=2, is_pit_out_lap=True))
    assert s.drivers[1].in_pit
    s.apply(ev.PitStop(ts=t(110), driver=1, lap_number=1, lane_duration=22.0))
    d = s.drivers[1]
    assert not d.in_pit and d.pit_stops == 1
    r = d.laps[1]
    assert r.track_status == "SC" and r.pit_in and r.compound == "SOFT" and r.tyre_age == 3
    s.apply(ev.StintUpdate(ts=t(90), driver=1, stint_number=2, compound="HARD", lap_start=2))
    s.apply(ev.LapCompleted(ts=t(180), driver=1, lap_number=2, lap_time=95.0, is_pit_out_lap=True))
    r2 = d.laps[2]
    assert r2.track_status == "GREEN" and r2.pit_out and r2.compound == "HARD" and r2.tyre_age == 1
    assert d.tyre_age == 1 and d.stint.new and d.best_lap == 90.0 and d.last_lap == 95.0


def test_retired_heuristic():
    s = RaceState()
    for drv in (1, 2):
        s.apply(ev.LapStarted(ts=t(0), driver=drv, lap_number=1))
    for lap in range(1, 8):
        s.apply(ev.LapCompleted(ts=t(lap * 90), driver=1, lap_number=lap, lap_time=90.0))
        s.apply(ev.LapStarted(ts=t(lap * 90), driver=1, lap_number=lap + 1))
    assert s.is_retired(s.drivers[2]) and not s.is_retired(s.drivers[1])
    s.apply(ev.TrackStatusUpdate(ts=t(640), status="RED"))
    assert not s.is_retired(s.drivers[2])  # red flag: nobody is "retired"


def test_parse_speed():
    assert parse_speed("max") == float("inf") and parse_speed("10x") == 10 and parse_speed(1) == 1.0


def _evs(n=5, step=1.0):
    return [ev.PositionUpdate(ts=t(i * step), driver=1, position=1) for i in range(n)]


def test_replay_pacing_speed():
    async def run():
        t0 = time.monotonic()
        out = [e async for e in ReplayEngine(_evs(5, 1.0), speed=10.0, lead_in=0)]
        return out, time.monotonic() - t0
    out, dt = asyncio.run(run())
    assert len(out) == 5 and 0.25 < dt < 1.5  # 4 s of media at 10x ~ 0.4 s


def test_replay_max_is_instant_and_start_offset_seeks():
    laps = [ev.LapStarted(ts=t(0), driver=1, lap_number=1)] + _evs(5, 100.0)[1:]

    async def run(offset, speed):
        t0 = time.monotonic()
        out = [e async for e in ReplayEngine(laps, speed=speed, start_offset=offset)]
        return out, time.monotonic() - t0
    out, dt = asyncio.run(run(0, float("inf")))
    assert len(out) == 5 and dt < 0.5
    # offset 250 s at 1x: events at 0..200 are instant, 300 and 400 are paced (100 s apart) -> use 100x
    out, dt = asyncio.run(run(250, 100.0))
    assert len(out) == 5 and 0.5 < dt < 3.0


def test_replay_pause_resume():
    async def run():
        eng = ReplayEngine(_evs(4, 1.0), speed=20.0, lead_in=0)
        got = []

        async def consume():
            async for e in eng:
                got.append(e)
        task = asyncio.create_task(consume())
        await asyncio.sleep(0.06)
        eng.pause()
        n = len(got)
        await asyncio.sleep(0.5)
        assert len(got) == n  # frozen while paused
        eng.resume()
        await task
        return got
    assert len(asyncio.run(run())) == 4
