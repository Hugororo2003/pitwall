"""End-to-end: replay a full (trimmed) real race through the feed and check the resulting state."""
import asyncio
from datetime import timedelta

from backend.feed import events as ev
from backend.feed.replay import OpenF1ReplaySource
from backend.state.race_state import RaceState
from backend.tests.conftest import FixtureClient


def replay_all(session_row):
    async def run():
        src = OpenF1ReplaySource(session_key=9472, speed="max", client=FixtureClient())
        src.session = session_row
        state = RaceState()
        async for e in src.events():
            state.apply(e)
        return state
    return asyncio.run(run())


def test_events_are_time_ordered(events):
    ts = [e.ts for e in events]
    assert ts == sorted(ts)
    assert any(isinstance(e, ev.LapCompleted) for e in events)


def test_final_positions_match_official_classification(session_row, official):
    state = replay_all(session_row)
    got = {d.code: d.position for d in state.classification()}
    assert len(got) == 20
    assert got == official
    assert [d.code for d in state.classification()][:3] == ["VER", "PER", "SAI"]


def test_stints_and_compounds_sensible(session_row):
    state = replay_all(session_row)
    for d in state.drivers.values():
        assert d.stints, d.code
        assert d.stints[0].start_lap == 1
        assert [s.number for s in d.stints] == list(range(1, len(d.stints) + 1))
        assert all(s.compound in ("SOFT", "MEDIUM", "HARD") for s in d.stints), d.code
        # one more stint than pit stops (allow +-1: lap-1 stop of a grid-start car etc.)
        assert abs(len(d.stints) - (d.pit_stops + 1)) <= 1, (d.code, len(d.stints), d.pit_stops)
        starts = [s.start_lap for s in d.stints]
        assert starts == sorted(starts)
        # dry-race rule: at least two different compounds used
        assert len({s.compound for s in d.stints}) >= 2, d.code
    assert state.drivers[1].compound == "SOFT" and state.drivers[1].stints[1].compound == "HARD"  # VER S-H-S


def test_lap_history(session_row):
    state = replay_all(session_row)
    ver = state.drivers[1]
    assert ver.completed_laps == 57 and len(ver.laps) == 57
    assert state.lap_count == 57 and state.finished
    first = ver.laps[1]
    assert first.compound == ver.stints[0].compound and first.tyre_age is not None
    assert all(r.track_status == "GREEN" for r in ver.laps.values())  # no SC/VSC/yellows in this race
    pit_in = [n for n, r in ver.laps.items() if r.pit_in]
    pit_out = [n for n, r in ver.laps.items() if r.pit_out]
    assert len(pit_in) == ver.pit_stops == 2
    assert pit_out == [n + 1 for n in pit_in]  # the out lap follows the in lap
    for n in pit_in:  # tyre changes on the out lap
        assert ver.laps[n].tyre_age is not None
        assert ver.laps[n + 1].tyre_age < ver.laps[n].tyre_age or ver.laps[n + 1].compound != ver.laps[n].compound
    assert ver.best_lap == min(r.lap_time for r in ver.laps.values())
    assert state.weather.air_temp is not None and not state.weather.rainfall
    assert not any(state.is_retired(d) for d in state.drivers.values())  # everyone classified


def test_seek_start_offset_fast_forwards(session_row):
    async def run():
        src = OpenF1ReplaySource(session_key=9472, speed="max", start_offset=3000, client=FixtureClient())
        src.session = session_row
        return [e async for e in src.events()]
    evs = asyncio.run(run())
    assert evs == sorted(evs, key=lambda e: e.ts)
    assert len(evs) > 1000


def test_in_pit_window_matches_pit_lane_time(events):
    """in_pit is True between pit entry (pit-in lap completed) and pit exit (PitStop event)."""
    s = RaceState()
    pits = {(e.driver, e.lap_number): e for e in events if isinstance(e, ev.PitStop)}
    checked = 0
    for e in events:
        s.apply(e)
        if isinstance(e, ev.LapCompleted) and e.is_pit_in_lap and (e.driver, e.lap_number) in pits:
            p = pits[(e.driver, e.lap_number)]
            assert s.drivers[e.driver].in_pit
            assert 0.8 * p.lane_duration < (p.ts - e.ts).total_seconds() < 1.05 * p.lane_duration  # pit.date ~ exit
            checked += 1
        if isinstance(e, ev.PitStop):
            assert not s.drivers[e.driver].in_pit
    assert checked >= 40
