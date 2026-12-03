"""Live feed tests: delta merging, .z decompression, frame decoding, conversion, recording round trip.

No network. The snapshot fixture is a trimmed real answer of the official feed (2026 Qatar GP race,
captured with Subscribe when no session was live); deltas are hand-built in the real wire shape.
"""
import asyncio
import base64
import json
import zlib
from pathlib import Path

import pytest

from backend.feed import events as ev
from backend.feed.live import LiveSource, RecordedSource
from backend.feed.livetiming_convert import LiveTimingConverter, parse_gap, parse_lap_time
from backend.feed.signalr import (RS, RawMessage, SignalRCoreClient, decode_frames, indexed,
                                  inflate_z, merge_delta, parse_ts)
from backend.state.race_state import RaceState

SNAP = json.loads((Path(__file__).parent / "fixtures" / "live" / "qatar_2026_snapshot.json").read_text())


def snapshot_msg():
    return RawMessage("snapshot", data=json.loads(json.dumps(SNAP)))


def feed(topic, data, ts="2026-11-29T16:10:00.5000000Z"):
    return RawMessage("feed", topic, data, parse_ts(ts))


def run(coro):
    return asyncio.run(coro)


# ------------------------------------------------------------------ merge / decode
def test_merge_nested_dict_and_scalar():
    s = {"Lines": {"1": {"Position": "1", "Sectors": [{"Value": "30.1"}, {"Value": "28.0"}]}}}
    merge_delta(s, {"Lines": {"1": {"Position": "2", "Sectors": {"1": {"Value": "28.5", "Status": 2}}}}})
    assert s["Lines"]["1"]["Position"] == "2"
    assert s["Lines"]["1"]["Sectors"][0] == {"Value": "30.1"}
    assert s["Lines"]["1"]["Sectors"][1] == {"Value": "28.5", "Status": 2}


def test_merge_list_grows_and_new_indexed_dict():
    s = {"Messages": [{"Message": "a"}]}
    merge_delta(s, {"Messages": {"2": {"Message": "c"}, "1": {"Message": "b"}}})
    assert [m and m["Message"] for m in s["Messages"]] == ["a", "b", "c"]
    t = merge_delta({}, {"Stints": {"0": {"Compound": "SOFT"}, "1": {"Compound": "HARD"}}})
    assert [x["Compound"] for x in indexed(t["Stints"])] == ["SOFT", "HARD"]


def test_merge_deleted_and_list_replace():
    s = {"PitTimes": {"1": {"a": 1}, "2": {"a": 2}}, "L": [1, 2, 3]}
    merge_delta(s, {"PitTimes": {"_deleted": ["1"]}, "L": [9]})
    assert list(s["PitTimes"]) == ["2"] and s["L"] == [9]


def _z(obj):
    c = zlib.compressobj(wbits=-zlib.MAX_WBITS)
    return base64.b64encode(c.compress(json.dumps(obj).encode()) + c.flush()).decode()


def test_inflate_z_roundtrip():
    payload = {"Entries": [{"Utc": "2026-01-01T00:00:00Z", "Cars": {"1": {"Channels": {"0": 11000}}}}]}
    assert inflate_z(_z(payload)) == payload


def test_decode_frames_feed_z_snapshot_ping_and_close():
    z = _z({"x": 1})
    text = (json.dumps({"type": 6}) + RS
            + json.dumps({"type": 1, "target": "feed",
                          "arguments": ["TrackStatus", {"Status": "2"}, "2026-11-29T16:00:00.1234567Z"]}) + RS
            + json.dumps({"type": 1, "target": "feed", "arguments": ["Foo.z", z, "2026-11-29T16:00:01Z"]}) + RS)
    msgs = decode_frames(text)
    assert [(m.topic, m.data) for m in msgs] == [("TrackStatus", {"Status": "2"}), ("Foo", {"x": 1})]
    assert msgs[0].ts.microsecond == 123456
    snap = decode_frames(json.dumps({"type": 3, "invocationId": "1",
                                     "result": {"A.z": z, "B": {"y": 2}}}) + RS)
    assert snap[0].kind == "snapshot" and snap[0].data == {"A": {"x": 1}, "B": {"y": 2}}
    with pytest.raises(ConnectionError):
        decode_frames(json.dumps({"type": 7, "error": "bye"}) + RS)
    with pytest.raises(ConnectionError):
        decode_frames(json.dumps({"type": 3, "invocationId": "1", "error": "no"}) + RS)


def test_client_reconnects_with_backoff_then_gives_up():
    calls = []

    class C(SignalRCoreClient):
        async def _session(self):
            calls.append(1)
            if len(calls) == 2:
                yield RawMessage("feed", "TrackStatus", {"Status": "1"})
            raise OSError("boom")

    async def go():
        return [m.kind async for m in C(backoff=[0, 0], max_attempts=2).messages()]

    with pytest.raises(ConnectionError):
        run(go())
    assert len(calls) >= 3


def test_parsers():
    assert parse_lap_time("1:27.741") == pytest.approx(87.741)
    assert parse_lap_time("27.5") == 27.5 and parse_lap_time("") is None
    assert parse_gap("+31.476") == 31.476 and parse_gap("1L") == "+1 LAP" and parse_gap("") is None
    assert parse_gap("LAP 57") == "LAP 57"


# ------------------------------------------------------------------ conversion
def test_snapshot_converts_and_builds_state():
    conv = LiveTimingConverter()
    events = conv.handle(snapshot_msg())
    s = RaceState().apply_all(events)
    assert len(s.drivers) == 22
    assert s.total_laps == 57 and s.lap_count == 57 and s.country == "Qatar"
    assert s.finished  # chequered flag message
    tower = s.tower()
    assert [r["code"] for r in tower[:3]] == ["ANT", "RUS", "PIA"]
    assert tower[0]["last"] == pytest.approx(85.799) and tower[1]["gap"] == pytest.approx(31.476)
    assert tower[8]["gap"] == "+1 LAP"
    assert s.drivers[63].stints[-1].compound == "HARD" and len(s.drivers[63].stints) == 3
    assert s.drivers[63].stints[1].start_lap == 12  # 11 laps on the first set
    assert s.drivers[63].pit_stops == 2
    assert s.weather.track_temp == 28.0 and not s.weather.rainfall
    assert conv.handle(snapshot_msg()) == []  # same data again (reconnect): no duplicates


def test_race_start_laps_pit_stop_and_deltas():
    conv = LiveTimingConverter()
    base = {
        "SessionInfo": {"Meeting": {"Name": "X GP", "Country": {"Name": "Y"}, "Circuit": {"ShortName": "Z"}},
                        "Key": 5, "Name": "Race", "StartDate": "2026-05-01T15:00:00"},
        "DriverList": {"1": {"RacingNumber": "1", "Tla": "AAA", "FullName": "A A", "TeamName": "T",
                             "TeamColour": "112233"}},
        "SessionStatus": {"Status": "Inactive"},
        "TimingData": {"Lines": {"1": {"RacingNumber": "1", "Position": "1", "NumberOfLaps": 0, "InPit": False}}},
        "TimingAppData": {"Lines": {"1": {"RacingNumber": "1", "Stints": [
            {"Compound": "SOFT", "New": "true", "StartLaps": 0, "TotalLaps": 0}]}}},
    }
    pre = conv.handle(RawMessage("snapshot", data=base, wall=parse_ts("2026-05-01T14:50:00Z")))
    assert not any(isinstance(e, (ev.LapStarted, ev.LapCompleted)) for e in pre)
    assert any(isinstance(e, ev.DriverInfo) and e.code == "AAA" for e in pre)
    assert any(isinstance(e, ev.StintUpdate) and e.compound == "SOFT" and e.lap_start == 1 for e in pre)

    started = conv.handle(feed("SessionStatus", {"Status": "Started"}, "2026-05-01T15:00:00Z"))
    assert [(type(e).__name__, e.lap_number) for e in started] == [("LapStarted", 1)]

    # lap 1 completes: sector deltas (dict-indexed), then NumberOfLaps + LastLapTime
    conv.handle(feed("TimingData", {"Lines": {"1": {"Sectors": {
        "0": {"Value": "30.000"}, "1": {"Value": "28.000"}, "2": {"Value": "27.500"}}}}}, "2026-05-01T15:01:25Z"))
    out = conv.handle(feed("TimingData", {"Lines": {"1": {
        "NumberOfLaps": 1, "LastLapTime": {"Value": "1:25.500"}}}}, "2026-05-01T15:01:26Z"))
    lc = next(e for e in out if isinstance(e, ev.LapCompleted))
    assert lc.lap_number == 1 and lc.lap_time == pytest.approx(85.5) and lc.sector_times == (30.0, 28.0, 27.5)
    assert any(isinstance(e, ev.LapStarted) and e.lap_number == 2 for e in out)

    # pit entry during lap 2, line crossed in the pit lane (lap 2 = pit-in lap), then pit exit
    conv.handle(feed("TimingData", {"Lines": {"1": {"InPit": True}}}, "2026-05-01T15:02:40Z"))
    out = conv.handle(feed("TimingData", {"Lines": {"1": {
        "NumberOfLaps": 2, "LastLapTime": {"Value": "1:35.000"}}}}, "2026-05-01T15:03:00Z"))
    lc = next(e for e in out if isinstance(e, ev.LapCompleted))
    ls = next(e for e in out if isinstance(e, ev.LapStarted))
    assert lc.is_pit_in_lap and ls.is_pit_out_lap and ls.lap_number == 3
    out = conv.handle(feed("TimingData", {"Lines": {"1": {"InPit": False, "PitOut": True}}},
                           "2026-05-01T15:03:20Z"))
    ps = next(e for e in out if isinstance(e, ev.PitStop))
    assert ps.lap_number == 2 and ps.lane_duration == pytest.approx(40.0)

    # new stint arrives as a dict-indexed delta
    out = conv.handle(feed("TimingAppData", {"Lines": {"1": {"Stints": {
        "1": {"Compound": "HARD", "New": "true", "StartLaps": 0, "TotalLaps": 0}}}}}))
    su = next(e for e in out if isinstance(e, ev.StintUpdate))
    assert (su.stint_number, su.compound, su.lap_start) == (2, "HARD", 3)

    # track status, race control (list snapshot then dict-indexed delta), weather, gaps, lap count
    assert conv.handle(feed("TrackStatus", {"Status": "4", "Message": "SCDeployed"}))[0].status == "SC"
    conv.handle(feed("RaceControlMessages", {"Messages": [
        {"Utc": "2026-05-01T15:05:00", "Lap": 3, "Category": "SafetyCar", "Message": "SAFETY CAR DEPLOYED"}]}))
    out = conv.handle(feed("RaceControlMessages", {"Messages": {"1": {
        "Utc": "2026-05-01T15:06:00", "Lap": 4, "Category": "Flag", "Flag": "GREEN", "Scope": "Track",
        "Message": "GREEN"}}}))
    assert len(out) == 1 and out[0].flag == "GREEN" and out[0].lap == 4
    out = conv.handle(feed("TimingData", {"Lines": {"1": {
        "GapToLeader": "", "IntervalToPositionAhead": {"Value": ""}}}}))
    assert out and out[0].gap_to_leader is None
    out = conv.handle(feed("WeatherData", {"AirTemp": "20.5", "TrackTemp": "30", "Rainfall": "1",
                                           "Humidity": "50", "Pressure": "1000", "WindSpeed": "2",
                                           "WindDirection": "90"}))
    assert out[0].rainfall and out[0].air_temp == 20.5
    assert conv.handle(feed("LapCount", {"CurrentLap": 4, "TotalLaps": 50}))[0].total_laps == 50


# ------------------------------------------------------------------ recording round trip
def test_record_and_replay_recording_gives_same_events(tmp_path):
    msgs = [snapshot_msg(), feed("TrackStatus", {"Status": "2"}),
            feed("TimingData", {"Lines": {"12": {"Position": "2"}, "63": {"Position": "1"}}})]
    for m in msgs:
        m.wall = parse_ts("2026-11-29T16:00:00Z")

    class Fake:
        async def messages(self):
            for m in msgs:
                yield m

    rec = tmp_path / "r.jsonl"

    async def collect(src):
        return [e async for e in src.events()]

    live_events = run(collect(LiveSource(messages=Fake(), record=rec)))
    assert rec.read_text().count("\n") == 3
    replayed = run(collect(RecordedSource(rec)))
    assert replayed == live_events
    s = RaceState().apply_all(replayed)
    assert s.track_status == "YELLOW" and s.drivers[63].position == 1 and s.drivers[12].position == 2


# ------------------------------------------------------------------ server live mode
def test_server_live_start_with_recording(tmp_path, monkeypatch):
    import time

    from fastapi.testclient import TestClient

    from backend.feed import live as live_mod
    from backend.server import live as server_live
    from backend.server.app import create_app

    rec = tmp_path / "r.jsonl"
    msgs = [snapshot_msg()]
    msgs[0].wall = parse_ts("2026-11-29T16:00:00Z")
    rec.write_text(json.dumps({"t": "2026-11-29T16:00:00Z", "kind": "snapshot", "data": msgs[0].data}) + "\n")
    monkeypatch.setattr(live_mod, "RECORDINGS_DIR", tmp_path)
    monkeypatch.setattr(server_live, "RECORDINGS_DIR", tmp_path)
    with TestClient(create_app(loader=lambda req: [])) as c:
        assert c.get("/api/live/recordings").json() == ["r.jsonl"]
        assert c.post("/api/live/start", json={"recording": "../x"}).status_code == 422
        assert c.post("/api/live/start", json={"recording": "r.jsonl"}).status_code == 200
        for _ in range(100):
            snap = c.get("/api/state").json()
            if snap["replay"]["finished"] or snap["tower"]:
                break
            time.sleep(0.05)
        assert len(snap["tower"]) == 22 and snap["session"]["total_laps"] == 57
        assert c.get("/api/live/status").json()["live"] is True
        assert c.post("/api/live/stop").json() == {"ok": True}
        assert c.get("/api/live/status").json() == {"live": False}
        assert c.get("/api/state").json()["session"] is None


# ------------------------------------------------------------------ lap time / lap count ordering
def _started_conv():
    conv = LiveTimingConverter()
    conv.handle(RawMessage("snapshot", data={
        "SessionStatus": {"Status": "Started"},
        "TimingData": {"Lines": {"1": {"RacingNumber": "1", "Position": "1", "NumberOfLaps": 0}}},
    }, wall=parse_ts("2026-05-01T15:00:00Z")))
    return conv


def _td(conv, data, ts):
    return conv.handle(feed("TimingData", {"Lines": {"1": data}}, ts))


def test_lap_time_then_lap_count_separate_messages():
    conv = _started_conv()
    assert _td(conv, {"LastLapTime": {"Value": "1:25.500"}}, "2026-05-01T15:01:25Z") == []
    out = _td(conv, {"NumberOfLaps": 1}, "2026-05-01T15:01:26Z")
    lc = next(e for e in out if isinstance(e, ev.LapCompleted))
    assert lc.lap_number == 1 and lc.lap_time == pytest.approx(85.5)
    assert any(isinstance(e, ev.LapStarted) and e.lap_number == 2 for e in out)


def test_lap_count_then_lap_time_separate_messages():
    conv = _started_conv()
    assert _td(conv, {"NumberOfLaps": 1}, "2026-05-01T15:01:25Z") == []  # waits for the time
    out = _td(conv, {"LastLapTime": {"Value": "1:25.500"}}, "2026-05-01T15:01:27Z")
    lc = next(e for e in out if isinstance(e, ev.LapCompleted))
    assert lc.lap_number == 1 and lc.lap_time == pytest.approx(85.5)
    assert any(isinstance(e, ev.LapStarted) and e.lap_number == 2 for e in out)


def test_pending_lap_falls_back_on_timeout_and_on_next_increment():
    conv = _started_conv()
    _td(conv, {"NumberOfLaps": 1}, "2026-05-01T15:01:25Z")
    out = conv.handle(feed("Heartbeat", {"Utc": "x"}, "2026-05-01T15:01:40Z"))  # > 10 s later
    lc = next(e for e in out if isinstance(e, ev.LapCompleted))
    assert lc.lap_number == 1 and lc.lap_time is None
    # next increment flushes a still-pending lap with no time, then waits for its own
    _td(conv, {"NumberOfLaps": 2}, "2026-05-01T15:02:50Z")
    out = _td(conv, {"NumberOfLaps": 3}, "2026-05-01T15:02:52Z")
    assert [e.lap_number for e in out if isinstance(e, ev.LapCompleted)] == [2]
