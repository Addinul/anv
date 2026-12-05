"""Dev runner: `python -m anv.main`. DB lives under data/ (git-ignored)."""

from __future__ import annotations

from pathlib import Path

from anv.api import create_app
from anv.env import load_env
from anv.store import Store

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"


def main() -> None:
    import uvicorn

    load_env()   # R1: local dev secrets; Azure app settings always win

    DATA_DIR.mkdir(exist_ok=True)
    store = Store(DATA_DIR / "anv.db")
    with store.connect(write=True) as db:
        store.init_schema(db)
    uvicorn.run(create_app(store), host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
