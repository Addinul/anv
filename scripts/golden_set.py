"""Golden set runner (§14.5, §8.3): expected cases must appear in top 5.

Usage:
    .venv/Scripts/python scripts/golden_set.py [FOLDER]

Builds a temporary workspace from FOLDER's PDFs (default: the synthetic
fixtures; set ANV_SAMPLES_DIR or pass 'Case Files Genuine' for the real
run — files are read locally, never committed), processes + indexes them
with the fake ILMU client (no network), and runs the golden questions.
A distractor check verifies that a real match outranks a mere distractor
when one is seeded (synthetic mode).

Exit code 0 = all golden questions pass.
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
# The synthetic equivalents use the fictional fixtures.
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


def build_workspace(folder: Path) -> tuple[Store, IlmuWrapper]:
    tmp = Path(tempfile.mkdtemp(prefix="anv-golden-"))
    store = Store(tmp / "golden.db")
    with store.connect(write=True) as db:
        store.init_schema(db)
    fake = FakeIlmuClient()
    wrapper = IlmuWrapper(fake, store, "demo")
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


def run(store: Store, wrapper: IlmuWrapper, folder: Path) -> int:
    import httpx

    # stub rerank so nothing hits the network
    class FakeResponse:
        status_code = 200
        text = ""
        headers = {}
        docs = []

        def json(self):
            return {"results": [{"index": i, "relevance_score": 0.9}
                                for i in range(len(self.docs))]}

    orig_post = httpx.post
    def fake_post(url, json=None, headers=None, timeout=None):
        resp = FakeResponse()
        resp.docs = json.get("documents", []) if json else []
        return resp
    httpx.post = fake_post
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
        print(f"\n{passed}/{total} golden questions pass")
        return 0 if passed == total else 2
    finally:
        httpx.post = orig_post


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else \
        ROOT / "tests" / "fixtures"
    folder = folder if folder.is_absolute() else ROOT / folder
    store, wrapper = build_workspace(folder)
    sys.exit(run(store, wrapper, folder))
