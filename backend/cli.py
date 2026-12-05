"""CLI: python -m backend.cli replay --year 2024 --country Bahrain --session Race --speed max"""
from __future__ import annotations

import argparse
import asyncio
import sys

from .alerts.engine import rc_alert
from .feed import events as ev
from .feed.replay import OpenF1ReplaySource
from .state.race_state import RaceState

# Spanish labels for the track status codes sent by the timing feed.
TRACK_ES = {"GREEN": "verde", "YELLOW": "amarilla", "RED": "roja", "SC": "SC", "VSC": "VSC"}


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


def fmt_rc(e: ev.RaceControlMessage) -> str:
    """Spanish text for a race-control message; falls back to the raw FIA text when no rule applies."""
    r = rc_alert(e)
    return r[1] if r else e.message


def print_tower(state: RaceState) -> None:
    total = f"/{state.total_laps}" if state.total_laps else ""
    w = state.weather
    track = TRACK_ES.get(state.track_status, state.track_status)
    print(f"\n=== Vuelta {state.lap_count}{total} | pista {track} | "
          f"aire {w.air_temp} pista {w.track_temp} lluvia {'sí' if w.rainfall else 'no'} ===")
    print(f"{'P':>2} {'Nº':>3} {'PIL':<4} {'Equipo':<16} {'Dif.':>9} {'Int':>8} {'Última':>9} {'Mejor':>9} "
          f"{'Neum.':<6} {'Edad':>4} {'Par':>3}  Notas")
    for r in state.tower():
        flags = ("BOX " if r["in_pit"] else "") + ("RET" if r["retired"] else "")
        tyre = (r["tyre"] or "-")[:4] + ("*" if r["new"] else "")
        print(f"{r['pos'] or '-':>2} {r['no']:>3} {r['code']:<4} {r['team'][:16]:<16} "
              f"{fmt_gap(r['gap']):>9} {fmt_gap(r['int']):>8} {fmt_lap(r['last']):>9} "
              f"{fmt_lap(r['best']):>9} {tyre:<6} {r['age'] if r['age'] is not None else '-':>4} "
              f"{r['stops']:>3}  {flags}")


async def replay(args) -> None:
    src = OpenF1ReplaySource(year=args.year, country=args.country, meeting=args.event,
                             session_name=args.session, speed=args.speed, start_offset=args.offset)
    s = src.session
    print(f"Sesión {s['session_key']}: {s.get('year')} {s.get('country_name')} - "
          f"{s.get('session_name')} ({s.get('circuit_short_name')})")
    print("Cargando datos (la primera vez se descargan y guardan en caché; respetando los límites de la API)...")
    src.load()
    state = RaceState()
    if args.laps:
        state.total_laps = args.laps
    last_printed = 0
    async for e in src.events():
        state.apply(e)
        if isinstance(e, ev.RaceControlMessage) and (args.all_rc or e.flag != "BLUE") \
                and state.race_start and e.ts >= state.race_start:
            lap = f"V{e.lap}" if e.lap is not None else "  "
            print(f"[DC {lap:>4}] {fmt_rc(e)}")
        if isinstance(e, ev.TrackStatusUpdate) and state.race_start and e.ts >= state.race_start:
            print(f"[PISTA] -> {TRACK_ES.get(e.status, e.status)}")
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
        print(f"Reproduciendo grabación {args.from_recording}")
    else:
        src = LiveSource(record=True if args.record else False)
        print("Conectando con el feed de cronometraje en directo (si no hay carrera, llega primero el estado de la última sesión)...")
        if args.record:
            print(f"Grabando mensajes en bruto en {src.recorder.path}")
    state = RaceState()
    last_lap = 0
    last_print = 0.0
    deadline = time.monotonic() + args.seconds if args.seconds else None

    async def consume():
        nonlocal last_lap, last_print
        async for e in src.events():
            state.apply(e)
            if isinstance(e, ev.RaceControlMessage) and (args.all_rc or e.flag != "BLUE"):
                lap = f"V{e.lap}" if e.lap is not None else "  "
                print(f"[DC {lap:>4}] {fmt_rc(e)}")
            if isinstance(e, ev.TrackStatusUpdate):
                print(f"[PISTA] -> {TRACK_ES.get(e.status, e.status)}")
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
    print(f"\n##### {state.session_name or 'sin sesión'} {state.country} | feed: {src.status} | "
          f"{src.stats['messages']} mensajes, {src.stats['events']} eventos #####")
    print_tower(state)


async def alerts(args) -> None:
    from .alerts.engine import AlertEngine
    src = OpenF1ReplaySource(year=args.year, country=args.country, meeting=args.event,
                             session_name=args.session, speed="max")
    print(f"Sesión {src.session['session_key']}: cargando (en caché tras la primera vez)...")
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
            print(f"[V{a.lap:>2}] {a.priority.upper():<5} {a.type:<17} [{ds}] {a.text}")
    pl = engine.pit_loss
    print(f"\n{n} alertas. Pérdida en boxes: {pl.seconds if pl else '-'} s ({pl.source if pl else '-'}, "
          f"{pl.samples if pl else 0} paradas)")


def main(argv=None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="pitwall",
                                description="Pitwall: torre de tiempos y alertas de estrategia de F1 por consola.")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("replay", help="repite una sesión pasada e imprime la torre de tiempos")
    r.add_argument("--year", type=int, required=True, help="año de la temporada")
    r.add_argument("--country", help="parte del nombre del país, p. ej. Bahrain")
    r.add_argument("--event", help="parte del nombre del evento/lugar/circuito, p. ej. Sakhir")
    r.add_argument("--session", default="Race", help="tipo de sesión (por defecto: Race)")
    r.add_argument("--speed", default="max", help="1, 10, 50x o max")
    r.add_argument("--offset", type=float, default=0.0, help="empezar N segundos después del inicio de la carrera")
    r.add_argument("--every", type=int, default=10, help="imprimir la torre cada N vueltas")
    r.add_argument("--laps", type=int, help="vueltas totales de la carrera (OpenF1 no las proporciona)")
    r.add_argument("--all-rc", action="store_true", help="mostrar también los mensajes de bandera azul")
    lv = sub.add_parser("live", help="conectar con el feed oficial de cronometraje en directo e imprimir la torre")
    lv.add_argument("--record", action="store_true", help="guardar los mensajes en bruto en la carpeta live_recordings/ de datos")
    lv.add_argument("--from-recording", help="reproducir una grabación .jsonl por el mismo conversor")
    lv.add_argument("--speed", default="max", help="velocidad de reproducción de la grabación: 1, 10x o max")
    lv.add_argument("--every", type=int, default=5, help="imprimir la torre cada N vueltas")
    lv.add_argument("--interval", type=float, default=60.0, help="imprimir también cada N segundos (0=desactivado)")
    lv.add_argument("--seconds", type=float, help="parar tras N segundos")
    lv.add_argument("--all-rc", action="store_true", help="mostrar también los mensajes de bandera azul")
    a = sub.add_parser("alerts", help="ejecutar el motor de alertas sobre una repetición completa e imprimir las alertas")
    a.add_argument("--year", type=int, required=True, help="año de la temporada")
    a.add_argument("--country", help="parte del nombre del país")
    a.add_argument("--event", help="parte del nombre del evento/lugar/circuito")
    a.add_argument("--session", default="Race", help="tipo de sesión (por defecto: Race)")
    a.add_argument("--laps", type=int, help="vueltas totales de la carrera (activa la supresión al final de carrera)")
    a.add_argument("--fav", help="números de los pilotos favoritos separados por comas, p. ej. 1,16")
    a.add_argument("--only-favs", action="store_true", help="descartar las alertas que no involucran a un favorito")
    args = p.parse_args(argv)
    runner = {"live": live, "alerts": alerts}.get(args.cmd, replay)
    asyncio.run(runner(args))


if __name__ == "__main__":
    main()
