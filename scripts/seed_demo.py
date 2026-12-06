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

# Wave 2 demo client documents — FICTIONAL (first line marks them, §18
# data rules). They exercise the classifier + event extraction so the
# demo shows one proposed hearing, one proposed meeting and one
# skipped non-legal file; the hearing is pre-confirmed for the agenda.
FICTIONAL_CLIENT_DOCS = {
    "fictional_hearing_notice.txt": """FICTIONAL TEST DOCUMENT

MAHKAMAH TINGGI SHAH ALAM
(Civil Division)

SUIT NO: 22A-2099-05/2027

Fiksyen Trading Sdn Bhd
and
Fiksyen Logistics Bhd

NOTICE OF CASE MANAGEMENT

TAKE NOTICE that the above case is fixed for case management before
the Honourable Judicial Commissioner on 12 January 2027 at 9:30 a.m.
at Court 3, Level 3, Palace of Justice, Putrajaya, and will continue
until 10:30 a.m.

Counsel are to file their case summaries three clear days before the
date above.

Dated: 1 December 2026

[Registrar]
""",
    "fictional_client_meeting_letter.txt": """FICTIONAL TEST DOCUMENT

FIKSYEN & RAKAN
Advocates & Solicitors

1 Fiksyen Square, 50000 Kuala Lumpur

15 December 2026

Encik Karim bin Fiksyen
Fiksyen Trading Sdn Bhd

Dear Encik Karim,

RE: FIKSYEN TRADING SDN BHD v FIKSYEN LOGISTICS BHD
    (Civil Suit No. 22A-2099-05/2027)

Thank you for your instructions. We would like to meet you at our
office to go through your witness statements before we exchange them.

We have set the appointment for 5 January 2027 at 3:00 p.m. at our
office at the address above. Please bring the delivery files you
showed us earlier. The meeting should take about an hour.

Please call us at the number above if the date is not convenient.

Yours faithfully,

for FIKSYEN & RAKAN
""",
    "fictional_unrelated_receipt.txt": """FICTIONAL TEST DOCUMENT

FIKSYEN MART
No. 88 Jalan Fiksyen, 43000 Kajang

RECEIPT

Date: 20 December 2026
Receipt no: FM-88231

3 x office stationery set        RM 45.00
1 x printer toner               RM 289.00
Delivery                         RM 10.00

Total                          RM 344.00

Paid by card. Thank you for shopping with us.

No refunds after 14 days.
""",
}


def _write_client_pdfs(pipeline, store, out_dir: Path) -> list[str]:
    """Render the fictional client documents as one-page PDFs, run them
    through the REAL pipeline (classify + events), and pre-confirm the
    hearing so the demo agenda is not empty. Returns the statuses."""
    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject, NameObject

    statuses: list[str] = []
    for name, text in FICTIONAL_CLIENT_DOCS.items():
        pdf_path = out_dir / name.replace(".txt", ".pdf")
        writer = PdfWriter()
        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Courier"),
        })
        page = writer.add_blank_page(width=595, height=842)
        page[NameObject("/Contents")] = writer._add_object(
            _text_stream(text))
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject(
                {NameObject("/F1"): font}),
        })
        with open(pdf_path, "wb") as fh:
            writer.write(fh)
        data = pdf_path.read_bytes()
        with store.connect(write=True) as db:
            doc_id = insert_document(db, store, "demo", pdf_path.name,
                                     data)
            store_pdf(store, "demo", data)
        pipeline.process("demo", doc_id)
        with store.connect() as db:
            status = db.execute(
                "SELECT status FROM documents WHERE id = ?",
                (doc_id,)).fetchone()["status"]
        statuses.append(f"{pdf_path.name}: {status}")
    # one confirmed hearing so "Coming up" is populated
    with store.connect(write=True) as db:
        db.execute(
            "UPDATE events SET status = 'confirmed' WHERE"
            " workspace_id = 'demo' AND status = 'proposed'"
            " AND kind = 'hearing'")
    return statuses


def _text_stream(text: str):
    """A one-font text content stream (same layout as the fixtures)."""
    from pypdf.generic import DecodedStreamObject as DSO
    lines = text.splitlines()
    parts = ["BT /F1 10 Tf 40 800 Td 12 TL"]
    for line in lines:
        escaped = line.replace("\\", r"\\").replace("(", r"\(") \
                      .replace(")", r"\)")
        parts.append(f"({escaped}) Tj T*")
    parts.append("ET")
    stream = DSO()
    stream.set_data("\n".join(parts).encode("latin-1", "replace"))
    return stream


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

    # Wave 2: the fictional client documents (classifier + events)
    fictional = _write_client_pdfs(pipeline, store, db_path.parent /
                                   "seed")
    for line in fictional:
        print(f"processed {line}")
    with store.connect(write=True) as db:
        proposed = db.execute(
            "SELECT COUNT(*) FROM events WHERE workspace_id = 'demo'"
            " AND status = 'proposed'").fetchone()[0]
        confirmed = db.execute(
            "SELECT COUNT(*) FROM events WHERE workspace_id = 'demo'"
            " AND status = 'confirmed'").fetchone()[0]
    print(f"events: {confirmed} confirmed, {proposed} proposed")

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
