"""Today + digest routes (Claude polish, 7 Dec).

GET  /api/{ws}/today          what's new, what's next, folder overview
GET  /api/{ws}/digest/preview the digest text as it would go out now
POST /api/{ws}/digest/send    send it now ("upon prompted")
POST /cron/digest/{slot}      8:30 / 12:30 / 17:30 MYT, called by the
                              scheduled GitHub workflow with a secret header;
                              outside /api/ so the workspace guard doesn't
                              ask for a session. Sends for every workspace
                              that has a channel configured.
"""

from __future__ import annotations

import hmac
import os

from fastapi import APIRouter, Header, HTTPException, Request

from datetime import datetime, timedelta, timezone

from anv.digest import (SLOTS, build_today, channels_configured, compose,
                        last_digest_at, run_digest)
from anv.store import Store, WORKSPACES


def _app_url(request: Request) -> str:
    return os.environ.get("ANV_BASE_URL") or str(request.base_url)


def make_router(store: Store, *, transport=None, smtp_factory=None):
    api = APIRouter()
    cron = APIRouter()

    def _check(workspace: str) -> None:
        if workspace not in WORKSPACES:
            raise HTTPException(404, "unknown workspace")

    @api.get("/{workspace}/today")
    def today(workspace: str):
        _check(workspace)
        with store.connect() as db:
            data = build_today(db, workspace)
        data["channels"] = channels_configured(workspace)
        return data

    @api.get("/{workspace}/digest/preview")
    def preview(workspace: str, request: Request, slot: str | None = None):
        _check(workspace)
        if slot is not None and slot not in SLOTS:
            raise HTTPException(400, "unknown slot")
        with store.connect() as db:
            data = build_today(db, workspace)
        return {"text": compose(data, slot, _app_url(request)),
                "channels": channels_configured(workspace)}

    @api.post("/{workspace}/digest/send")
    def send_now(workspace: str, request: Request):
        _check(workspace)
        # the demo is public: one on-demand send a minute, so nobody can
        # flood the webhook or the inbox
        with store.connect() as db:
            last = last_digest_at(db, workspace)
        if last and datetime.now(timezone.utc) - last < timedelta(seconds=60):
            raise HTTPException(429, "Sent a moment ago. Try again in a"
                                     " minute.")
        return run_digest(store, workspace, None, app_url=_app_url(request),
                          transport=transport, smtp_factory=smtp_factory)

    @cron.post("/cron/digest/{slot}")
    def scheduled(slot: str, request: Request,
                  x_cron_secret: str = Header(default="")):
        secret = os.environ.get("CRON_SECRET", "")
        if not secret or not hmac.compare_digest(x_cron_secret, secret):
            raise HTTPException(404, "not found")
        if slot not in SLOTS:
            raise HTTPException(400, "unknown slot")
        sent = {}
        for ws in WORKSPACES:
            if channels_configured(ws):
                result = run_digest(store, ws, slot,
                                    app_url=_app_url(request),
                                    transport=transport,
                                    smtp_factory=smtp_factory)
                sent[ws] = result["channels"]
        return {"slot": slot, "sent": sent}

    return api, cron
