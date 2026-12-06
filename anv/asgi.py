"""Production entrypoint for Azure App Service (spec §16.8).

App Service runs the startup command from `.deployment`/Oryx config:
    gunicorn -w 1 -k uvicorn.workers.UvicornWorker anv.asgi:app
One worker because /home is a network share and SQLite is single-writer.
Data (SQLite DB + uploaded files) lives under /home/data.
"""

from __future__ import annotations

import os

from anv.api import create_app
from anv.datadir import resolve_data_dir
from anv.store import Store

DATA_DIR = resolve_data_dir(os.environ.get("ANV_DATA_DIR"))


def build_app():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    store = Store(DATA_DIR / "anv.db", journal_delete=True)
    with store.connect(write=True) as db:
        store.init_schema(db)
    return create_app(store)


app = build_app()
