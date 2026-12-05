"""FastAPI route skeleton — shared base only.

Areas own their routers: ingest/, reader/, organiser/, library/, assistant/,
digest/, demo/ each add an APIRouter under anv/<area>/ and register it here.
The base provides: app factory, workspace guard, static PWA serving, health.
"""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from anv.store import Store, WORKSPACES

WEB_DIR = Path(__file__).resolve().parent.parent.parent / "web"

_WS_PATH = re.compile(r"^/api/([^/]+)/")


def create_app(store: Store) -> FastAPI:
    app = FastAPI(title="ANV", version="0.1.0")

    # Area routers register here as they land, e.g.:
    #   from anv.ingest.routes import router as ingest_router
    #   app.include_router(ingest_router)

    @app.middleware("http")
    async def workspace_guard(request: Request, call_next):
        """/api/<workspace>/... is the only shape; unknown workspaces 404."""
        match = _WS_PATH.match(request.url.path)
        if match and match.group(1) not in WORKSPACES:
            return JSONResponse(status_code=404, content={"detail": "unknown workspace"})
        return await call_next(request)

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

    if WEB_DIR.exists():
        app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")

    return app
