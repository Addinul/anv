"""Production entrypoint for Azure App Service (spec §16.8).

App Service runs the startup command from `.deployment`/Oryx config:
    gunicorn -w 1 -k uvicorn.workers.UvicornWorker anv.asgi:app
One worker because /home is a network share and SQLite is single-writer.
Data (SQLite DB + uploaded files) lives under /home/data.
"""

from __future__ import annotations

import logging
import os
import threading

from anv.api import create_app
from anv.datadir import resolve_data_dir
from anv.store import Store

DATA_DIR = resolve_data_dir(os.environ.get("ANV_DATA_DIR"))

log = logging.getLogger("anv.asgi")


def _start_backfill(store: Store) -> None:
    """R21: one daemon thread summarising up to 60 judgments whose
    ai_summary is still NULL (both workspaces), one at a time — read
    connection → AI call → short write, never a write transaction
    across an AI call. Skipped entirely when no ILMU key is set; a
    failed call just leaves the row for the next start."""
    if not os.environ.get("ILMU_API_KEY"):
        return

    def run() -> None:
        try:
            from anv.ilmu import AIUnavailable, make_client
            from anv.reader.pipeline import backfill_summaries

            def factory(workspace_id: str):
                return make_client()

            done = backfill_summaries(store, factory, limit=60)
            if any(done.values()):
                log.info("ai summaries backfilled: %s", done)
        except AIUnavailable:
            log.info("ai summaries backfill skipped: AI unavailable")
        except Exception:   # a backfill failure must never stop the app
            log.exception("ai summaries backfill failed")

    threading.Thread(target=run, name="anv-summary-backfill",
                     daemon=True).start()


def build_app():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    store = Store(DATA_DIR / "anv.db", journal_delete=True)
    with store.connect(write=True) as db:
        store.init_schema(db)
    _start_backfill(store)
    return create_app(store)


app = build_app()
