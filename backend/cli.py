"""CLI: python -m backend.cli replay --year 2024 --country Bahrain --session Race --speed max"""
from __future__ import annotations

import argparse
import asyncio
import sys

from .feed import events as ev
from .feed.replay import OpenF1ReplaySource
from .state.race_state import RaceState


def fmt_lap(t) -> str:
    if t is None:
        return "   -    "
    m, s = divmod(t, 60)
    return f"{int(m)}:{s:06.3f}"


def fmt_gap(g) -> str:
    if g is None:
        return "-"
    if isinstance(g, str):
        return g
    return f"+{g:.3f}"


def print_tower(state: RaceState) -> None:
    total = f"/{state.total_laps}" if state.total_laps else ""
    w = state.weather
    print(f"\n=== Lap {state.lap_count}{total} | track {state.track_status} | "
          f"air {w.air_temp} track {w.track_temp} rain {'Y' if w.rainfall else 'N'} ===")
    print(f"{'P':>2} {'No':>3} {'DRV':<4} {'Team':<16} {'Gap':>9} {'Int':>8} {'Last':>9} {'Best':>9} "
          f"{'Tyre':<6} {'Age':>3} {'Stp':>3}  Flags")
    for r in state.tower():
        flags = ("PIT " if r["in_pit"] else "") + ("OUT" if r["retired"] else "")
        tyre = (r["tyre"] or "-")[:4] + ("*" if r["new"] else "")
        print(f"{r['pos'] or '-':>2} {r['no']:>3} {r['code']:<4} {r['team'][:16]:<16} "
              f"{fmt_gap(r['gap']):>9} {fmt_gap(r['int']):>8} {fmt_lap(r['last']):>9} "
              f"{fmt_lap(r['best']):>9} {tyre:<6} {r['age'] if r['age'] is not None else '-':>3} "
              f"{r['stops']:>3}  {flags}")


async def replay(args) -> None:
    src = OpenF1ReplaySource(year=args.year, country=args.country, meeting=args.event,
                             session_name=args.session, speed=args.speed, start_offset=args.offset)
    s = src.session
    print(f"Session {s['session_key']}: {s.get('year')} {s.get('country_name')} - "
          f"{s.get('session_name')} ({s.get('circuit_short_name')})")
    print("Loading data (first run downloads and caches; throttled to API limits)...")
    src.load()
    state = RaceState()
    if args.laps:
        state.total_laps = args.laps
    last_printed = 0
    async for e in src.events():
        state.apply(e)
        if isinstance(e, ev.RaceControlMessage) and (args.all_rc or e.flag != "BLUE") \
                and state.race_start and e.ts >= state.race_start:
            lap = f"L{e.lap}" if e.lap is not None else "  "
            print(f"[RC {lap:>4}] {e.category}/{e.flag or '-'} {e.message}")
        if isinstance(e, ev.TrackStatusUpdate) and state.race_start and e.ts >= state.race_start:
            print(f"[TRACK] -> {e.status}")
        if state.lap_count >= last_printed + args.every and state.lap_count > last_printed:
            last_printed = (state.lap_count // args.every) * args.every
            if last_printed > 0:
                print_tower(state)
    print("\n##### FINAL #####")
    print_tower(state)


async def live(args) -> None:
    """Live timing tower from the official feed (or from a recording with --from-recording)."""
    import time

    from .feed.live import LiveSource, RecordedSource
    from .feed.replay import parse_speed

    if args.from_recording:
        src = RecordedSource(args.from_recording, parse_speed(args.speed))
        print(f"Replaying recording {args.from_recording}")
    else:
        src = LiveSource(record=True if args.record else False)
        print("Connecting to the live timing feed (the last session's state arrives first when idle)...")
        if args.record:
            print(f"Recording raw messages to {src.recorder.path}")
    state = RaceState()
    last_lap = 0
    last_print = 0.0
    deadline = time.monotonic() + args.seconds if args.seconds else None

    async def consume():
        nonlocal last_lap, last_print
        async for e in src.events():
            state.apply(e)
            if isinstance(e, ev.RaceControlMessage) and (args.all_rc or e.flag != "BLUE"):
                lap = f"L{e.lap}" if e.lap is not None else "  "
                print(f"[RC {lap:>4}] {e.category}/{e.flag or '-'} {e.message}")
            if isinstance(e, ev.TrackStatusUpdate):
                print(f"[TRACK] -> {e.status}")
            now = time.monotonic()
            if (state.lap_count >= last_lap + args.every and state.lap_count > last_lap)                     or (args.interval and now - last_print >= args.interval and state.drivers):
                last_lap = state.lap_count
                last_print = now
                print_tower(state)
            if deadline and now > deadline:
                break
    try:
        if deadline:
            await asyncio.wait_for(consume(), args.seconds + 5)
        else:
            await consume()
    except (asyncio.TimeoutError, KeyboardInterrupt):
        pass
    print(f"\n##### {state.session_name or 'no session'} {state.country} | feed: {src.status} | "
          f"{src.stats['messages']} messages, {src.stats['events']} events #####")
    print_tower(state)


async def alerts(args) -> None:
    from .alerts.engine import AlertEngine
    src = OpenF1ReplaySource(year=args.year, country=args.country, meeting=args.event,
                             session_name=args.session, speed="max")
    print(f"Session {src.session['session_key']}: loading (cached after first run)...")
    src.load()
    state = RaceState()
    if args.laps:
        state.total_laps = args.laps
    favs = [int(x) for x in args.fav.split(",")] if args.fav else []
    engine = AlertEngine(favourites=favs, only_favourites=args.only_favs)
    n = 0
    async for e in src.events():
        state.apply(e)
        for a in engine.process(state, e):
            n += 1
            ds = ",".join(state.drivers[d].code or str(d) for d in a.drivers if d in state.drivers)
            print(f"[L{a.lap:>2}] {a.priority.upper():<5} {a.type:<17} [{ds}] {a.text}")
    pl = engine.pit_loss
    print(f"\n{n} alerts. Pit loss: {pl.seconds if pl else '-'} s ({pl.source if pl else '-'}, "
          f"{pl.samples if pl else 0} stops)")


def main(argv=None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="backend.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("replay", help="replay a past session and print a timing tower")
    r.add_argument("--year", type=int, required=True)
    r.add_argument("--country", help="country name substring, e.g. Bahrain")
    r.add_argument("--event", help="meeting/location/circuit substring, e.g. Sakhir")
    r.add_argument("--session", default="Race")
    r.add_argument("--speed", default="max", help="1, 10, 50x or max")
    r.add_argument("--offset", type=float, default=0.0, help="start N seconds after race start")
    r.add_argument("--every", type=int, default=10, help="print tower every N laps")
    r.add_argument("--laps", type=int, help="total race laps (not provided by OpenF1)")
    r.add_argument("--all-rc", action="store_true", help="also print blue flag messages")
    lv = sub.add_parser("live", help="connect to the official live timing feed and print a tower")
    lv.add_argument("--record", action="store_true", help="save raw messages to data/live_recordings/")
    lv.add_argument("--from-recording", help="feed a recorded .jsonl through the same converter")
    lv.add_argument("--speed", default="max", help="recording playback speed: 1, 10x or max")
    lv.add_argument("--every", type=int, default=5, help="print tower every N laps")
    lv.add_argument("--interval", type=float, default=60.0, help="also print every N seconds (0=off)")
    lv.add_argument("--seconds", type=float, help="stop after N seconds")
    lv.add_argument("--all-rc", action="store_true", help="also print blue flag messages")
    a = sub.add_parser("alerts", help="run the alert engine over a full replay and print the alerts")
    a.add_argument("--year", type=int, required=True)
    a.add_argument("--country")
    a.add_argument("--event")
    a.add_argument("--session", default="Race")
    a.add_argument("--laps", type=int, help="total race laps (enables end-of-race suppression)")
    a.add_argument("--fav", help="comma-separated favourite driver numbers, e.g. 1,16")
    a.add_argument("--only-favs", action="store_true", help="drop alerts that do not involve a favourite")
    args = p.parse_args(argv)
    runner = {"live": live, "alerts": alerts}.get(args.cmd, replay)
    asyncio.run(runner(args))


if __name__ == "__main__":
    main()
