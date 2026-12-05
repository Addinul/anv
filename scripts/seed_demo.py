"""Demo workspace seed (§8.10, §16.8): load public judgments locally.

Run on YOUR machine (never upload the case files to Azure):
    .venv/Scripts/python scripts/seed_demo.py "Case Files Public"

Reads the git-ignored public judgments, processes + indexes them into the
demo workspace of a local database (data/anv.db by default; pass --db for
another path). The deployed app keeps using its own empty demo workspace
until you export/restore a seeded database or run the seed with the API
key on the server — see README "Demo seeding" for the options.

Files are read from disk only; nothing is committed. IDs are masked in
all displayed text by the reader (§18).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from anv.ilmu import IlmuWrapper, make_client  # noqa: E402
from anv.ingest.routes import insert_document, store_pdf  # noqa: E402
from anv.library.search import Indexer  # noqa: E402
from anv.reader.pipeline import ReaderPipeline  # noqa: E402
from anv.store import Store  # noqa: E402


def seed(folder: Path, db_path: Path, live: bool) -> int:
    store = Store(db_path)
    with store.connect(write=True) as db:
        store.init_schema(db)

    client_factory = make_client if live else None
    if live:
        wrapper = IlmuWrapper(make_client(), store, "demo")
    else:
        # offline mode: no AI — tags from catchwords only, no embeddings.
        # _OfflineClient raises AIUnavailable on any call attempt.
        from anv.ilmu import AIUnavailable

        class _OfflineAttr:
            def __getattr__(self, name):
                return _OfflineAttr()

            def __call__(self, *a, **k):
                raise AIUnavailable("credit", "offline seed mode")

        class _OfflineClient:
            def __getattr__(self, name):
                return _OfflineAttr()

        wrapper = IlmuWrapper(_OfflineClient(), store, "demo")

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

    # process in two passes so citation matching can find earlier docs
    doc_ids = []
    for pdf in pdfs:
        data = pdf.read_bytes()
        with store.connect(write=True) as db:
            doc_id = insert_document(db, store, "demo", pdf.name, data)
            store_pdf(store, "demo", data)
        reading = pipeline.process("demo", doc_id)
        doc_ids.append((pdf.name, doc_id, reading))
        # offline tags: the folder name is the team-verified topic
        # (docs/demo-sources.md §18 — verified by humans, data not code)
        topic = pdf.parent.name
        if topic and topic.lower() not in ("case files public", "."):
            from anv.reader.tags import ensure_tag, tag_document
            with store.connect(write=True) as db:
                tag_id = ensure_tag(db, "demo", "topic", topic.replace(
                    "-", " ").title())
                tag_document(db, doc_id, tag_id, source="headnote")
        print(f"processed {pdf.name}: {reading.layout}, "
              f"{len(reading.passages)} paragraphs")

    if live:
        indexer = Indexer(store, wrapper)
        n = indexer.index("demo")
        print(f"embedded {n} paragraphs (live ILMU)")
    else:
        print("offline mode: skipped embeddings (run with --live when the"
              " API key is set)")

    with store.connect() as db:
        total = db.execute(
            "SELECT COUNT(*) FROM documents WHERE workspace_id = 'demo'"
        ).fetchone()[0]
        tagged = db.execute(
            "SELECT COUNT(DISTINCT dt.document_id) FROM document_tags dt"
            " JOIN documents d ON d.id = dt.document_id"
            " WHERE d.workspace_id = 'demo'").fetchone()[0]
    print(f"\ndemo workspace: {total} documents, {tagged} tagged")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", nargs="?", default="Case Files Public")
    ap.add_argument("--db", default="data/anv.db")
    ap.add_argument("--live", action="store_true",
                    help="use the real ILMU API (embeddings + AI tags)")
    args = ap.parse_args()
    folder = Path(args.folder)
    folder = folder if folder.is_absolute() else ROOT / folder
    db_path = Path(args.db)
    db_path = db_path if db_path.is_absolute() else ROOT / db_path
    sys.exit(seed(folder, db_path, args.live))
