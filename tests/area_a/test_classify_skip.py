"""Review fix 3: the reader.classify AI call is skipped when the reader
already identifies the document as a judgment — a wrong "unrelated"
answer must never drop a real judgment out of research."""

from __future__ import annotations

import json
from pathlib import Path

from anv.ilmu import IlmuWrapper
from anv.ingest.routes import insert_document, store_pdf
from anv.reader.pipeline import ReaderPipeline
from tests.area_a.test_calendar import ScriptedClient

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def _process(store, fixture, responses=None):
    data = (FIXTURES / fixture).read_bytes()
    with store.connect(write=True) as db:
        doc_id = insert_document(db, store, "demo", fixture, data)
        store_pdf(store, "demo", data)
    client = ScriptedClient(responses or [])
    ReaderPipeline(store, IlmuWrapper(client, store, "demo")) \
        .process("demo", doc_id)
    return doc_id, client


def _classify_calls(store) -> int:
    """reader.classify rows in ai_calls — the wrapper logs every call."""
    with store.connect() as db:
        return db.execute(
            "SELECT COUNT(*) FROM ai_calls WHERE feature ="
            " 'reader.classify'").fetchone()[0]


def test_identified_judgment_makes_no_classify_call(store):
    """s01 (LexisNexis reported, catchwords + citation): the reader
    already knows it is a judgment — no reader.classify AI call, even
    though the scripted client would answer 'unrelated'."""
    before = _classify_calls(store)
    doc_id, client = _process(store, "s01_reported_mlj_star_pages.pdf", [
        # if classify ran, it would return this and lose the judgment
        json.dumps({"doc_type": "unrelated", "client": None,
                    "summary": "not legal"}),
    ])
    assert _classify_calls(store) == before
    with store.connect() as db:
        row = db.execute(
            "SELECT kind, status FROM documents WHERE id = ?",
            (doc_id,)).fetchone()
        assert row["kind"] == "judgment"      # the wrong answer ignored
        assert row["status"] == "processed"
        assert db.execute(
            "SELECT COUNT(*) FROM judgments WHERE document_id = ?",
            (doc_id,)).fetchone()[0] == 1


def test_mlju_and_portal_fixtures_skip_classify(store):
    """s02 (MLJU [n] paragraphs, citation) and s06 (court-portal
    e-filing) are recognised layouts — no classify call for either."""
    for fixture in ("s02_mlju_paragraphs.pdf",
                    "s06_court_portal_footer.pdf"):
        before = _classify_calls(store)
        _, client = _process(store, fixture, [
            json.dumps({"doc_type": "unrelated", "client": None,
                        "summary": "not legal"})])
        assert _classify_calls(store) == before, fixture


def test_generic_file_still_gets_classified(store):
    """A generic-layout file with no citation is exactly the case
    classification exists for — the call still happens."""
    # build a small generic PDF (no markers, enough text to not need OCR)
    from tests.fixtures.make_fixtures import _write_pdf
    data_dir = store.path.parent
    generic = data_dir / "generic_test.pdf"
    lines = ["FICTIONAL TEST DOCUMENT",
             "A plain letter about a fictional client matter, written to",
             "confirm a meeting and ask for some documents. We refer to",
             "your instructions in the matter of Fiksyen Trading Sdn Bhd",
             "and to the agreement signed between the parties earlier.",
             "We confirm our appointment to review the documents at our",
             "office and to go through the draft witness statements.",
             "Please bring the original agreement to the meeting, and",
             "also the correspondence with the other side's solicitors.",
             "Thank you for your attention to this matter; please call",
             "our office if the date is not convenient for you.",
             ""]
    _write_pdf(generic, [lines])
    data = generic.read_bytes()
    with store.connect(write=True) as db:
        doc_id = insert_document(db, store, "demo", "letter.pdf", data)
        store_pdf(store, "demo", data)
    client = ScriptedClient([
        json.dumps({"doc_type": "client_letter", "client": "Fiksyen",
                    "summary": "A client letter."}),
        json.dumps({"events": []}),
    ])
    before = _classify_calls(store)
    ReaderPipeline(store, IlmuWrapper(client, store, "demo")) \
        .process("demo", doc_id)
    assert _classify_calls(store) == before + 1
    with store.connect() as db:
        row = db.execute(
            "SELECT kind, doc_type FROM documents WHERE id = ?",
            (doc_id,)).fetchone()
        assert row["kind"] == "client"
        assert row["doc_type"] == "client_letter"
