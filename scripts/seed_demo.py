"""Demo workspace seed (§8.10): load public judgments through the REAL
pipeline. R10: no folder-name tags; offline mode removed.

Run on YOUR machine (case files are read locally and never committed,
never uploaded via git):
    .venv/Scripts/python scripts/seed_demo.py "Case Files Public"

Requires ILMU_API_KEY (.env or the environment — R1 loader). Everything
goes through ReaderPipeline + Indexer exactly like the app: catchword
topic tags, AI tags for catchword-less docs, citations, embeddings;
scanned files land as needs_ocr (R8). The demo then behaves exactly as
the lawyer's real workspace (§16.7: topics come from the documents).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from anv.env import load_env  # noqa: E402
from anv.ilmu import IlmuWrapper, make_client  # noqa: E402
from anv.ingest.routes import insert_document, store_pdf  # noqa: E402
from anv.library.search import Indexer  # noqa: E402
from anv.reader.pipeline import ReaderPipeline  # noqa: E402
from anv.store import Store  # noqa: E402


def seed(folder: Path, db_path: Path) -> int:
    load_env()          # R1: local .env; existing env always wins
    store = Store(db_path)
    # R13: refuse to write a database that also holds real-workspace
    # rows — a seeded demo DB must never travel with real data
    if db_path.exists():
        with store.connect() as db:
            has_real = db.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE name IN"
                " ('documents')").fetchone()[0]
        if has_real:
            with store.connect() as db:
                real_rows = db.execute(
                    "SELECT COUNT(*) FROM documents WHERE"
                    " workspace_id = 'real'").fetchone()[0]
            if real_rows:
                raise SystemExit(
                    f"refusing: {db_path} already holds {real_rows}"
                    " real-workspace rows; seed into a fresh"
                    " database (--db data/demo-seed.db)")
    with store.connect(write=True) as db:
        store.init_schema(db)

    wrapper = IlmuWrapper(make_client(), store, "demo")
    pipeline = ReaderPipeline(store, wrapper)

    seen: set[str] = set()
    pdfs = []
    for pattern in ("*.pdf", "*.PDF"):
        for p in folder.rglob(pattern):
            key = str(p.resolve()).lower()
            if key not in seen:
                seen.add(key)
                pdfs.append(p)
    pdfs.sort(key=lambda p: str(p).lower())

    for pdf in pdfs:
        data = pdf.read_bytes()
        with store.connect(write=True) as db:
            doc_id = insert_document(db, store, "demo", pdf.name, data)
            store_pdf(store, "demo", data)
        reading = pipeline.process("demo", doc_id)
        with store.connect() as db:
            status = db.execute("SELECT status FROM documents WHERE id = ?",
                                (doc_id,)).fetchone()["status"]
        print(f"processed {pdf.name}: {reading.layout}, "
              f"{len(reading.passages)} paragraphs, {status}")

    indexer = Indexer(store, wrapper)
    n = indexer.index("demo")
    print(f"embedded {n} paragraphs (live ILMU)")

    with store.connect() as db:
        total = db.execute(
            "SELECT COUNT(*) FROM documents WHERE workspace_id = 'demo'"
        ).fetchone()[0]
        tagged = db.execute(
            "SELECT COUNT(DISTINCT dt.document_id) FROM document_tags dt"
            " JOIN documents d ON d.id = dt.document_id"
            " WHERE d.workspace_id = 'demo'").fetchone()[0]
        needs_ocr = db.execute(
            "SELECT COUNT(*) FROM documents WHERE workspace_id = 'demo'"
            " AND status = 'needs_ocr'").fetchone()[0]
        cost = db.execute(
            "SELECT COALESCE(SUM(est_rm), 0), COUNT(*) FROM ai_calls"
        ).fetchone()
    print(f"\ndemo workspace: {total} documents, {tagged} tagged,"
          f" {needs_ocr} awaiting OCR (extra)")
    print(f"seed cost: RM{cost[0]:.4f} across {cost[1]} ILMU calls"
          " (from ai_calls)")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", nargs="?", default="Case Files Public")
    ap.add_argument("--db", default="data/demo-seed.db",
                    help="output database (fresh file; refuses one"
                         " holding real-workspace rows)")
    args = ap.parse_args()
    folder = Path(args.folder)
    folder = folder if folder.is_absolute() else ROOT / folder
    db_path = Path(args.db)
    db_path = db_path if db_path.is_absolute() else ROOT / db_path
    db_path.parent.mkdir(exist_ok=True)
    sys.exit(seed(folder, db_path))
