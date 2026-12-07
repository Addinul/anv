"""FastAPI route skeleton — shared base only.

Areas own their routers: ingest/, reader/, organiser/, library/, assistant/,
digest/, demo/ each add an APIRouter under anv/<area>/ and register it here.
The base provides: app factory, workspace guard + owner login for the real
workspace (review fix 5), static PWA serving, health routes.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from anv import auth
from anv.store import Store, WORKSPACES

WEB_DIR = Path(__file__).resolve().parent.parent.parent / "web"

_WS_PATH = re.compile(r"^/api/([^/]+)/")


def create_app(store: Store, ilmu_client_factory=None) -> FastAPI:
    app = FastAPI(title="ANV", version="0.1.0")
    # Compress CSS/JS/JSON over 1 KB: the app shell drops from ~27 KB to ~7 KB
    # of CSS on a phone connection (Lighthouse "Enable text compression").
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    sessions = auth.Sessions(os.environ.get("SESSION_SECRET", "dev-secret"))

    # Area routers (§17.3): each area implements its API contract in
    # anv/<area>/routes.py; registration here is the integration point
    # seat 1 owns.
    from anv.demo.routes import router as demo_router
    from anv.ilmu.routes import make_router as make_ilmu_router
    from anv.ingest.routes import make_router as make_ingest_router
    from anv.library.routes import make_router as make_library_router
    from anv.organiser.routes import make_router as make_organiser_router
    from anv.reader.routes import make_router as make_reader_router

    app.include_router(make_ingest_router(store), prefix="/api")
    app.include_router(make_reader_router(store), prefix="/api")
    app.include_router(make_organiser_router(store), prefix="/api")
    app.include_router(make_library_router(store, ilmu_client_factory),
                       prefix="/api")
    app.include_router(make_ilmu_router(store), prefix="/api")
    # Wave 2: /api/{ws}/events + the .ics feed at /feeds/{token}.ics
    # (the feed mounts at the root so Google can fetch it with no
    # session cookie; the workspace guard only matches /api/ paths)
    from anv.calendar import register as register_calendar
    register_calendar(app, store)
    app.include_router(demo_router, prefix="/api")
    # Claude polish: Today screen + digests (8:30 / 12:30 / 17:30 MYT)
    from anv.digest.routes import make_router as make_digest_router
    digest_api, digest_cron = make_digest_router(store)
    app.include_router(digest_api, prefix="/api")
    app.include_router(digest_cron)

    @app.middleware("http")
    async def workspace_guard(request: Request, call_next):
        """/api/<workspace>/... only; unknown workspaces 404. The real
        workspace requires an owner session (§8.11); until
        OWNER_PASSWORD_HASH is configured it is disabled outright (fix 5)."""
        match = _WS_PATH.match(request.url.path)
        if match:
            ws = match.group(1)
            if ws not in WORKSPACES:
                return JSONResponse(
                    status_code=404, content={"detail": "unknown workspace"})
            if ws == "real":
                if not auth.owner_hash_configured():
                    return JSONResponse(status_code=503,
                                        content=auth._DISABLED_MSG)
                token = request.cookies.get(auth.COOKIE_NAME)
                if request.url.path != "/api/real/login" and \
                        not sessions.valid(token):
                    return JSONResponse(
                        status_code=401, content={"detail": "login required"})
        return await call_next(request)

    @app.post("/api/real/login")
    def login(body: dict, request: Request, response: Response):
        ip = auth.client_ip(request)
        if sessions.is_locked_out(ip):
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many attempts. Try again in 15 minutes."})
        if not auth.verify_password(body.get("password", ""),
                                    os.environ["OWNER_PASSWORD_HASH"]):
            sessions.record_failure(ip)
            return JSONResponse(status_code=401,
                                content={"detail": "wrong password"})
        sessions.record_success(ip)
        token = sessions.create()
        response.set_cookie(
            auth.COOKIE_NAME, token,
            httponly=True, secure=True, samesite="lax",
            max_age=auth.SESSION_TTL_SECONDS,
        )
        return {"ok": True}

    @app.post("/api/real/logout")
    def logout(request: Request, response: Response):
        sessions.drop(request.cookies.get(auth.COOKIE_NAME))
        response.delete_cookie(auth.COOKIE_NAME)
        return {"ok": True}

    @app.get("/api/health")
    def health():
        return {"ok": True}

    @app.get("/healthz")
    def healthz():
        """App Service health-check probe: app is up and the store answers."""
        try:
            with store.connect() as db:
                db.execute("SELECT 1 FROM settings LIMIT 1")
        except Exception:
            return JSONResponse(status_code=503, content={"ok": False})
        return {"ok": True}

    @app.middleware("http")
    async def static_revalidate(request: Request, call_next):
        """Claude clean-up: the app shell (HTML/JS/CSS) is re-checked on
        every load — 'no-cache' still allows a cheap 304 via the ETag — so
        a phone never keeps an old screen after a deploy."""
        response = await call_next(request)
        if not request.url.path.startswith("/api/") \
                and request.url.path != "/healthz":
            response.headers["Cache-Control"] = "no-cache"
        return response

    if WEB_DIR.exists():
        app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")

    return app
