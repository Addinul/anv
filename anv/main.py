"""Create the app from the real environment (dev runner: `python -m anv.main`)."""

from __future__ import annotations

from pathlib import Path

from anv.api import create_app
from anv.store import Store

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    import uvicorn

    store = Store(ROOT / "anv.db")
    with store.connect() as db:
        store.init_schema(db)
    uvicorn.run(create_app(store), host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
