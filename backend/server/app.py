"""FastAPI app: REST (races, replay control), WebSocket snapshots, and the built web panel at `/`."""
from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Callable, List, Literal, Optional, Sequence, Union

from fastapi import FastAPI, HTTPException, Query, WebSocket
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ..feed import events as ev
from ..feed.openf1 import LIVE_LOCK_MESSAGE, OpenF1LiveLock
from ..feed.replay import parse_speed
from ..paths import is_frozen, web_dist
from ..version import __version__
from .live import register_live_routes
from .quiet import install_quiet_handler
from .session import SessionError, SessionManager
from .sources import list_races, load_replay_events

log = logging.getLogger(__name__)

WEB_DIST = web_dist()


class StartRequest(BaseModel):
    year: Optional[int] = None
    country: Optional[str] = None
    session: str = "Race"
    session_key: Optional[int] = None  # exact pick from /api/sessions; avoids country ambiguity
    speed: Union[float, str] = "max"
    total_laps: Optional[int] = None
    start_offset: float = 0.0


class FavouritesRequest(BaseModel):
    drivers: List[int] = []
    only: Optional[bool] = None  # True: the engine drops alerts that do not involve a favourite


class ControlRequest(BaseModel):
    action: Literal["pause", "resume", "speed"]
    speed: Union[float, str, None] = None


def create_app(loader: Optional[Callable[[StartRequest], Sequence[ev.FeedEvent]]] = None) -> FastAPI:
    """`loader` turns a StartRequest into events; tests inject a fixture-based one (no network)."""
    manager = SessionManager(loader or load_replay_events)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        install_quiet_handler(asyncio.get_running_loop())
        manager.start_publisher()
        yield
        await manager.shutdown()

    app = FastAPI(title="F1 race engineer panel", lifespan=lifespan, version=__version__)
    app.state.manager = manager

    @app.get("/api/sessions")
    def sessions(year: int = Query(..., ge=2018, le=2100)):
        try:
            return list_races(year)
        except OpenF1LiveLock:
            raise HTTPException(503, LIVE_LOCK_MESSAGE)
        except Exception as exc:
            raise HTTPException(502, f"OpenF1 sessions lookup failed: {exc}")

    @app.get("/api/version")
    async def _version() -> dict:
        return {"version": __version__}

    @app.get("/api/state")
    def state():
        return json.loads(manager.snapshot_json())

    @app.post("/api/favourites")
    def favourites(req: FavouritesRequest):
        manager.set_favourites(req.drivers, req.only)
        return {"ok": True}

    @app.post("/api/replay/start")
    async def start(req: StartRequest):
        try:
            speed = parse_speed(req.speed)
        except ValueError:
            raise HTTPException(422, f"bad speed {req.speed!r}")
        if not speed > 0:
            raise HTTPException(422, "speed must be > 0")
        try:
            events = await asyncio.to_thread(manager.loader, req)  # first run downloads data
        except OpenF1LiveLock:
            raise HTTPException(503, LIVE_LOCK_MESSAGE)
        except LookupError as exc:
            raise HTTPException(404, str(exc))
        except Exception as exc:
            raise HTTPException(502, f"could not load replay: {exc}")
        manager.start(events, speed, req.start_offset, req.total_laps)
        return {"ok": True, "events": len(events)}

    @app.post("/api/replay/control")
    def control(req: ControlRequest):
        try:
            if req.action == "pause":
                manager.pause()
            elif req.action == "resume":
                manager.resume()
            else:
                if req.speed is None:
                    raise HTTPException(422, "speed required for action 'speed'")
                try:
                    speed = parse_speed(req.speed)
                except ValueError:
                    raise HTTPException(422, f"bad speed {req.speed!r}")
                if not speed > 0:
                    raise HTTPException(422, "speed must be > 0")
                manager.set_speed(speed)
        except SessionError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=409)
        return {"ok": True}

    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket):
        await ws.accept()
        manager.clients.add(ws)
        try:
            await ws.send_text(manager.snapshot_json())  # latest state immediately on connect
            while True:
                msg = await ws.receive()  # client messages are ignored
                if msg["type"] == "websocket.disconnect":
                    break
        finally:
            manager.clients.discard(ws)

    register_live_routes(app, manager)  # /api/live/* (backend/server/live.py)

    # Registered last so the API and /ws routes take precedence over the static files.
    if (WEB_DIST / "app.html").exists():
        @app.get("/", include_in_schema=False)
        async def _root() -> RedirectResponse:
            return RedirectResponse("/app.html")

        app.mount("/", StaticFiles(directory=str(WEB_DIST), html=True), name="web")
    elif is_frozen():
        log.error("Falta el panel web (%s/app.html): la aplicación empaquetada está incompleta", WEB_DIST)

    return app
