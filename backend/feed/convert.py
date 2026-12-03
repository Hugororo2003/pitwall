"""Convert raw OpenF1 endpoint rows into time-ordered normalized events.

Timing conventions (verified against 2024 Bahrain, session_key 9472):
- laps: `date_start` is when the lap starts (crossing the line, or for a pit-out lap the pit-entry line);
  the lap completes at date_start + lap_duration (fallback: next lap's date_start).
- pit: `date` is roughly when the car leaves the pit lane; `lap_number` is the pit-IN lap. The pit-out
  lap (is_pit_out_lap) starts at pit entry, so the car is "in pit" between that LapStarted and PitStop.
- stints carry no timestamp: emitted at the start of their first lap.
- race_control timestamps have 1 s resolution; TrackStatus is derived from them.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from . import events as ev


def parse_ts(s: str) -> datetime:
    return datetime.fromisoformat(s)  # OpenF1 gives offset-aware ISO strings (+00:00)


def derive_track_status(msg: ev.RaceControlMessage, current: str) -> Optional[str]:
    """Return the new track status implied by a race control message, or None if unchanged."""
    text = msg.message.upper()
    if msg.category == "SafetyCar":
        if "VIRTUAL SAFETY CAR DEPLOYED" in text:
            return "VSC"
        if "SAFETY CAR DEPLOYED" in text:
            return "SC"
        return None  # "IN THIS LAP", "ENDING": status persists until track clear
    if msg.category == "Flag" and (msg.scope or "").lower() == "track":
        flag = (msg.flag or "").upper()
        if flag == "RED":
            return "RED"
        if flag == "YELLOW" or flag == "DOUBLE YELLOW":
            return "YELLOW"
        if flag in ("GREEN", "CLEAR"):
            return "GREEN"
    return None


def convert_session(session: dict, data: dict) -> list:
    """session: row from `sessions`; data: {endpoint: rows}. Returns events sorted by timestamp."""
    out: list = []  # (ts, seq, event); seq keeps emission order for equal timestamps

    def add(e):
        out.append((e.ts, len(out), e))

    start = parse_ts(session["date_start"])
    add(ev.SessionInfoEvent(
        ts=start - timedelta(hours=12), session_key=session.get("session_key"),
        meeting_name=session.get("location", ""), country=session.get("country_name", ""),
        circuit=session.get("circuit_short_name", ""), session_name=session.get("session_name", ""),
        year=session.get("year", 0)))

    for d in data.get("drivers", []):
        add(ev.DriverInfo(ts=start - timedelta(hours=12), number=d["driver_number"],
                          code=d.get("name_acronym") or "", name=d.get("full_name") or "",
                          team=d.get("team_name") or "", team_colour=d.get("team_colour") or ""))

    pit_in_laps = {(p["driver_number"], p["lap_number"]) for p in data.get("pit", [])}
    laps_by_driver: dict = {}
    for l in data.get("laps", []):
        laps_by_driver.setdefault(l["driver_number"], {})[l["lap_number"]] = l

    lap_start_ts: dict = {}  # (driver, lap) -> ts
    # Stints first so that, at equal timestamps, the stint is applied before LapStarted.
    for l_by in laps_by_driver.values():
        for n, l in l_by.items():
            if l.get("date_start"):
                lap_start_ts[(l["driver_number"], n)] = parse_ts(l["date_start"])
    for s in data.get("stints", []):
        d, ls = s["driver_number"], s["lap_start"]
        ts = lap_start_ts.get((d, ls))
        if ts is None:  # lap not in laps endpoint: use nearest later known lap start
            later = [t for (dd, n), t in lap_start_ts.items() if dd == d and n >= ls]
            ts = min(later) if later else start
        add(ev.StintUpdate(ts=ts, driver=d, stint_number=s["stint_number"],
                           compound=(s.get("compound") or "UNKNOWN").upper(), lap_start=ls,
                           tyre_age_at_start=s.get("tyre_age_at_start") or 0))

    for d, l_by in laps_by_driver.items():
        for n, l in sorted(l_by.items()):
            if not l.get("date_start"):
                continue
            ts0 = parse_ts(l["date_start"])
            pit_out = bool(l.get("is_pit_out_lap"))
            add(ev.LapStarted(ts=ts0, driver=d, lap_number=n, is_pit_out_lap=pit_out))
            dur = l.get("lap_duration")
            if dur is not None:
                end = ts0 + timedelta(seconds=dur)
            elif (n + 1) in l_by and l_by[n + 1].get("date_start"):
                end = parse_ts(l_by[n + 1]["date_start"])
            else:
                continue  # unfinished lap (retirement / session end)
            add(ev.LapCompleted(
                ts=end, driver=d, lap_number=n, lap_time=dur,
                sector_times=(l.get("duration_sector_1"), l.get("duration_sector_2"),
                              l.get("duration_sector_3")),
                is_pit_out_lap=pit_out, is_pit_in_lap=(d, n) in pit_in_laps))

    for p in data.get("pit", []):
        add(ev.PitStop(ts=parse_ts(p["date"]), driver=p["driver_number"], lap_number=p["lap_number"],
                       lane_duration=p.get("lane_duration"), stop_duration=p.get("stop_duration")))

    for r in data.get("position", []):
        add(ev.PositionUpdate(ts=parse_ts(r["date"]), driver=r["driver_number"], position=r["position"]))
    for r in data.get("intervals", []):
        add(ev.IntervalUpdate(ts=parse_ts(r["date"]), driver=r["driver_number"],
                              gap_to_leader=r.get("gap_to_leader"), interval=r.get("interval")))
    for r in data.get("weather", []):
        add(ev.WeatherUpdate(
            ts=parse_ts(r["date"]), air_temp=r.get("air_temperature"), track_temp=r.get("track_temperature"),
            humidity=r.get("humidity"), pressure=r.get("pressure"), rainfall=bool(r.get("rainfall")),
            wind_speed=r.get("wind_speed"), wind_direction=r.get("wind_direction")))

    rc_events = []
    for r in sorted(data.get("race_control", []), key=lambda r: r["date"]):
        rc_events.append(ev.RaceControlMessage(
            ts=parse_ts(r["date"]), category=r.get("category") or "", flag=r.get("flag"),
            scope=r.get("scope"), message=r.get("message") or "", lap=r.get("lap_number"),
            driver=r.get("driver_number"), sector=r.get("sector")))
    status = "GREEN"
    for m in rc_events:
        add(m)
        new = derive_track_status(m, status)
        if new is not None and new != status:
            status = new
            add(ev.TrackStatusUpdate(ts=m.ts, status=new))

    out.sort(key=lambda t: (t[0], t[1]))
    return [e for _, _, e in out]
