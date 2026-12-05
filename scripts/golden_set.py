"""Golden set runner (§14.5, §8.3): expected cases must appear in top 5.

Usage:
    .venv/Scripts/python scripts/golden_set.py [FOLDER] [--live] [--db PATH]

Default (no --live): the fake ILMU client — CI-safe, measures the FTS
path only. --live (R9): loads .env (R1), embeds with ilmu-embedding-v1,
runs the questions through the real hybrid search + bge-reranker (BM
queries through the real rewrite model), and prints the cost from
ai_calls. Real folders are read locally and never committed.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from anv.ilmu import IlmuWrapper  # noqa: E402
from anv.ingest.routes import insert_document, store_pdf  # noqa: E402
from anv.library.search import Indexer, Search  # noqa: E402
from anv.reader.pipeline import ReaderPipeline  # noqa: E402
from anv.store import Store  # noqa: E402
from tests.conftest import FakeIlmuClient  # noqa: E402

# §14.5 entries (bail topic; the golden set must grow to 3+ topics — §16.7).
GOLDEN_SYNTHETIC = [
    {"question": "setting aside a judgment obtained by fraud",
     "expect": "Fictional Pioneer"},
    {"question": "fraud exception to a guarantee",
     "expect": "Fictional Bank"},
    {"question": "second application fresh evidence",
     "expect": "Fictional Supplier"},
]

GOLDEN_REAL = [
    {"question": "factors for setting quantum of bail",
     "expect": "SOO SHIOK LIONG"},
    {"question": "landmark case on quantum of bail",
     "expect": "SOO SHIOK LIONG"},
    {"question": "prinsip jaminan tidak boleh menghukum",
     "expect": "SOO SHIOK LIONG"},
    {"question": "prinsip jaminan tidak boleh menghukum",
     "expect": "EU CHAI HUAT"},
    {"question": "passport surrender condition",
     "expect": "TENGKU ADNAN"},
    {"question": "current practice on quantum of bail",
     "expect": "EU CHAI HUAT"},
]


def build_workspace(folder: Path, live: bool = False
                    ) -> tuple[Store, IlmuWrapper]:
    """Process + index the folder. live=True (R9) uses the real ILMU API:
    AI tags for catchword-less docs, ilmu-embedding-v1 vectors. The
    default fake client keeps CI offline."""
    tmp = Path(tempfile.mkdtemp(prefix="anv-golden-live-" if live
                                else "anv-golden-"))
    store = Store(tmp / "golden.db")
    with store.connect(write=True) as db:
        store.init_schema(db)
    if live:
        from anv.env import load_env
        from anv.ilmu import make_client
        load_env()
        wrapper = IlmuWrapper(make_client(), store, "demo")
    else:
        wrapper = IlmuWrapper(FakeIlmuClient(), store, "demo")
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
        pipeline.process("demo", doc_id)
    indexer = Indexer(store, wrapper)
    indexer.index("demo")
    return store, wrapper


def run(store: Store, wrapper: IlmuWrapper, folder: Path,
        live: bool = False) -> int:
    import httpx

    if not live:
        # stub rerank so nothing hits the network (fake mode only)
        class FakeResponse:
            status_code = 200
            text = ""
            headers = {}
            docs = []

            def json(self):
                return {"results": [{"index": i, "relevance_score": 0.9}
                                    for i in range(len(self.docs))]}

        def fake_post(url, json=None, headers=None, timeout=None):
            resp = FakeResponse()
            resp.docs = json.get("documents", []) if json else []
            return resp

        orig_post = httpx.post
        httpx.post = fake_post
    else:
        orig_post = None
    try:
        search = Search(store, wrapper)
        golden = GOLDEN_REAL if folder.name != "fixtures" else GOLDEN_SYNTHETIC
        passed = 0
        for entry in golden:
            hits = search.search("demo", entry["question"], limit=5)
            names = [h.case_name or "" for h in hits[:5]]
            ok = any(entry["expect"].lower() in n.lower() for n in names)
            status = "PASS" if ok else "FAIL"
            print(f"[{status}] {entry['question'][:50]}")
            print(f"        expect: {entry['expect']}")
            print(f"        top 5:  {names}")
            passed += ok
        total = len(golden)
        mode = "LIVE" if live else "fake"
        print(f"\n{passed}/{total} golden questions pass ({mode})")
        if live:
            with store.connect() as db:
                cost = db.execute(
                    "SELECT COALESCE(SUM(est_rm), 0), COUNT(*) FROM"
                    " ai_calls").fetchone()
            print(f"cost: RM{cost[0]:.4f} across {cost[1]} ILMU calls"
                  " (from ai_calls)")
        return 0 if passed == total else 2
    finally:
        if orig_post is not None:
            httpx.post = orig_post


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("folder", nargs="?", default="tests/fixtures")
    ap.add_argument("--live", action="store_true",
                    help="real ILMU: embeddings, rerank, query rewrite"
                         " (R9); default is the fake client for CI")
    ap.add_argument("--db", default=None,
                    help="reuse an existing processed database instead"
                         " of rebuilding")
    args = ap.parse_args()

    if args.db:
        from anv.ilmu import make_client
        store = Store(Path(args.db))
        if args.live:
            from anv.env import load_env
            load_env()
        wrapper = IlmuWrapper(make_client(), store, "demo")
        sys.exit(run(store, wrapper, Path(args.folder), live=args.live))
    store, wrapper = build_workspace(Path(args.folder), live=args.live)
    sys.exit(run(store, wrapper, Path(args.folder), live=args.live))
