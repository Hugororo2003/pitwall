import json

from backend.tools.export_demo import build_demo, expand_frame


def test_export_structure_and_final_frame(events):
    doc, text = build_demo(events, 2024, "Bahrain", every=60)
    assert json.loads(text) == doc
    assert doc["version"] == 1
    assert {"year", "country", "event", "session", "source", "generated_at"} <= set(doc["meta"])
    assert len(text.encode()) < 3_000_000
    ts = [f["t"] for f in doc["frames"]]
    assert len(ts) > 10 and ts == sorted(ts) and len(set(ts)) == len(ts)
    assert [f["na"] for f in doc["frames"]] == sorted(f["na"] for f in doc["frames"])

    last = expand_frame(doc, len(doc["frames"]) - 1)
    assert last["replay"]["finished"] is True
    assert len(last["tower"]) == 20
    assert [r["pos"] for r in last["tower"]] == list(range(1, 21))
    assert all(r["code"] and r["team"] for r in last["tower"])
    assert last["session"]["lap"] > 50
    assert last["alerts"], "a full race should raise alerts"
    # same keys as the live snapshot rows
    assert {"pos", "no", "code", "team", "colour", "gap", "int", "last", "best", "tyre", "stops"} <= set(last["tower"][0])


def test_export_matches_live_snapshot(events):
    from backend.server.session import Run, build_snapshot, jsonable
    doc, _ = build_demo(events, 2024, "Bahrain", every=120)
    run = Run(events, float("inf"))
    for e in run.events:
        run.apply(e)
    run.finished = True
    live = jsonable(build_snapshot(run))
    live["replay"]["speed"] = None
    assert expand_frame(doc, len(doc["frames"]) - 1) == live


def test_snapshot_marks_finished_replay():
    from backend.server.session import Run, build_snapshot
    run = Run([], 1.0)
    run.meeting = "Monaco"
    live = build_snapshot(run)["session"]
    assert live["finished"] is False and live["name"] == "Monaco"
    run.finished = True
    done = build_snapshot(run)["session"]
    assert done["finished"] is True and done["name"] == "Monaco · finalizada"
