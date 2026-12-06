"""Area D 'Runs on ILMU' panel (§8.8, F12): the ai_calls log.

Every number shown comes from the ai_calls table — the wrapper wrote it
there (§7.3); this router only reads. No figures are computed here.
"""

from __future__ import annotations

import os

from fastapi import APIRouter, HTTPException

from anv.store import Store, WORKSPACES


def make_router(store: Store) -> APIRouter:
    api = APIRouter()

    def _check(workspace: str) -> None:
        if workspace not in WORKSPACES:
            raise HTTPException(404, "unknown workspace")

    @api.get("/{workspace}/ai-calls")
    def ai_calls(workspace: str):
        """Last 50 calls for this workspace, per-model totals, and the
        overall call count and est. cost."""
        _check(workspace)
        with store.connect() as db:
            calls = db.execute(
                "SELECT at, feature, model, prompt_tokens,"
                " completion_tokens, cached_tokens, est_rm, billing,"
                " latency_ms, ok, no_capture FROM ai_calls"
                " WHERE workspace_id = ? ORDER BY at DESC, id DESC LIMIT 50",
                (workspace,)).fetchall()
            totals = db.execute(
                "SELECT model, COUNT(*) AS calls, SUM(prompt_tokens),"
                " SUM(completion_tokens), SUM(est_rm) FROM ai_calls"
                " WHERE workspace_id = ? GROUP BY model"
                " ORDER BY calls DESC, model",
                (workspace,)).fetchall()
            overall = db.execute(
                "SELECT COUNT(*) AS calls, SUM(est_rm) FROM ai_calls"
                " WHERE workspace_id = ?", (workspace,)).fetchone()
        return {
            "calls": [{
                "at": r["at"],
                "feature": r["feature"],
                "model": r["model"],
                "prompt_tokens": r["prompt_tokens"],
                "completion_tokens": r["completion_tokens"],
                "cached_tokens": r["cached_tokens"],
                "est_rm": r["est_rm"],
                "billing": r["billing"],
                "latency_ms": r["latency_ms"],
                "ok": r["ok"],
                "no_capture": r["no_capture"],
            } for r in calls],
            "totals": [{
                "model": r["model"],
                "calls": r["calls"],
                "prompt_tokens": r["SUM(prompt_tokens)"],
                "completion_tokens": r["SUM(completion_tokens)"],
                "est_rm": r["SUM(est_rm)"],
            } for r in totals],
            "overall": {
                "calls": overall["calls"],
                "est_rm": overall["SUM(est_rm)"],
            },
            "host_region": os.environ.get("ANV_HOST_REGION") or None,
        }

    return api
