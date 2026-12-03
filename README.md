# F1 live race engineer (personal, local)

Backend that replays past sessions (OpenF1 historical API, 2023+) into a normalized event stream,
builds a race state, and (later) computes strategy alerts for a local web UI. A live SignalR source
(`backend/feed/live.py`) is stubbed with the same `FeedSource` interface.

The official F1 static archive returns HTTP 401, so replay uses https://api.openf1.org/v1/ instead.

## Setup (Windows)

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt

## Run

    # replay a race, print the timing tower every 10 laps + race control messages
    .venv\Scripts\python -m backend.cli replay --year 2024 --country Bahrain --session Race --speed max
    # options: --speed 1|10x|max  --offset <seconds after start>  --every N  --laps 57  --all-rc

The first run downloads the session and caches it in `data/cache/openf1/<session_key>/` (gitignored);
requests are throttled to respect OpenF1 limits. Later runs are offline.

## Web panel (timing tower + race control, updated during a replay)

Backend (FastAPI, `backend/server/`) plus a Vite + TypeScript frontend (`web/`, no framework).

    # one-time: frontend dependencies and build (output goes to web/dist, served by the backend)
    cd web
    npm install
    npm run build
    cd ..

    # start the panel: http://127.0.0.1:8000
    .venv\Scripts\python -m backend.server

Pick a year and race in the panel, then Iniciar (first run of a race downloads and caches it).
Pausa/Reanudar and 1x/10x/30x/max work during the replay. Favourites (★) are stored in the browser.

Frontend development with hot reload: run the backend as above, then in another terminal
`cd web` and `npm run dev`, and open http://127.0.0.1:5173 (Vite proxies `/api` and `/ws` to :8000).

API (for debugging): `GET /api/sessions?year=2024`, `POST /api/replay/start`
`{year, country, session, session_key?, speed, total_laps?, start_offset?}`,
`POST /api/replay/control` `{action: pause|resume|speed, speed?}`, `GET /api/state`, WebSocket `/ws`.

## Tests

    .venv\Scripts\python -m pytest -q backend

Fixture: `backend/tests/fixtures/bahrain_2024_race/` (trimmed 2024 Bahrain GP; rebuild with
`python -m backend.tests.make_fixture`).

## Layout

- `backend/feed/` events (normalized dataclasses), `openf1.py` (client+cache), `convert.py`, `replay.py`
  (ReplayEngine: speed, start offset, pause/resume), `live.py` (stub)
- `backend/state/` `RaceState` (apply events) and typed models (drivers, stints, lap history, weather)

## Directo (official F1 live timing)

`backend/feed/live.py` + `signalr.py` + `livetiming_convert.py` connect to the official live timing feed
(ASP.NET Core SignalR, `https://livetiming.formula1.com/signalrcore`, JSON protocol over WebSockets) and
convert it to the same normalized events as the replay. Only the free public topics are subscribed
(TimingData, TimingAppData, TimingStats, DriverList, RaceControlMessages, TrackStatus, SessionInfo,
SessionStatus, LapCount, WeatherData, ExtrapolatedClock, TopThree, PitLaneTimeCollection, PitStopSeries,
Heartbeat); `CarData.z` / `Position.z` need F1 TV and are not used. Personal, non-commercial use only. The
legacy `/signalr` endpoint answers 401 today. No login is needed for these topics.

    # terminal: tower every 5 laps and every 60 s, race control messages; --record saves raw messages
    .venv\Scripts\python -m backend.cli live --record
    # re-feed a recording through the same converter (offline test; --speed 1|10x|max)
    .venv\Scripts\python -m backend.cli live --from-recording data\live_recordings\<timestamp>.jsonl

Panel: with the server running, `POST /api/live/start` `{"record": true}` starts live mode
(`{"recording": "<file>.jsonl", "speed": "max"}` replays a recording as if live), `POST /api/live/stop`,
`GET /api/live/status`, `GET /api/live/recordings`. The panel is updated as for a replay.

Notes: with no session running, Subscribe still returns the full state of the last session (useful for a
connectivity check), then goes silent. Joining mid-session only gives the current state: last/best lap,
stints and pit-stop count are seeded (pit stop lap numbers are 0 = unknown), the lap history is not available.

## Strategy and alerts

- `backend/strategy/`: `pit_loss.py` (per-stop loss estimated from the session's own in/out laps, blended with an
  approximate per-circuit table, default 22 s), `pace.py` (clean laps, per-stint fit, tyre cliff),
  `projection.py` (rejoin position if a driver pits now; SC x0.5, VSC x0.65), `gaps.py` (closing rate, laps to
  DRS range), `undercut.py` (undercut threat).
- `backend/alerts/`: `AlertEngine` (rules, priorities alta/media/baja, cooldowns, optional favourites filter).
  Alerts are in every WebSocket snapshot and `GET /api/state` under `alerts`; `POST /api/favourites`
  `{drivers: [numbers], only?: bool}` sets the favourites.
- Web: alerts panel with "solo favoritos", browser notifications (button), beep and "voz de radio" (es-ES).
- Inspect the alerts of a whole race: `python -m backend.cli alerts --year 2024 --country Bahrain --laps 57 [--fav 1,16]`.
