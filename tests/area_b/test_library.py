"""Area B: indexing, hybrid search, file card, brief (§17.2, §16.3-16.5)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from anv.ilmu import IlmuWrapper
from anv.ingest.routes import insert_document, store_pdf
from anv.library.card import Brief, FileCard
from anv.library.search import Indexer, Search, _rrf
from anv.reader.pipeline import ReaderPipeline
from tests.conftest import FakeIlmuClient

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


@pytest.fixture(scope="module")
def _all_fixtures():
    return ["s01_reported_mlj_star_pages.pdf",
            "s02_mlju_paragraphs.pdf",
            "s03_reported_mlj_star_and_paras.pdf",
            "s04_reported_mlj_paras_no_star.pdf",
            "s05_mlju_fully_bm.pdf"]


@pytest.fixture()
def client(store, rerank_stub):
    """App client with the fake ILMU client injected for library routes."""
    from anv.api import create_app
    from fastapi.testclient import TestClient

    app = create_app(store, ilmu_client_factory=FakeIlmuClient)
    return TestClient(app)


@pytest.fixture()
def rerank_stub(monkeypatch):
    """Patch httpx.post so wrapper.rerank never hits the real ILMU API."""
    import httpx

    class FakeResponse:
        status_code = 200
        text = ""
        headers = {}

        def json(self):
            return {"results": [{"index": 0, "relevance_score": 0.9}]}

    def fake_post(url, json=None, headers=None, timeout=None):
        return FakeResponse()

    monkeypatch.setattr(httpx, "post", fake_post)


@pytest.fixture()
def library(store, _all_fixtures, rerank_stub):
    """A processed demo library of 5 fixtures (fake AI everywhere)."""
    fake = FakeIlmuClient()
    wrapper = IlmuWrapper(fake, store, "demo")
    pipeline = ReaderPipeline(store, wrapper)
    ids = {}
    for name in _all_fixtures:
        data = (FIXTURES / name).read_bytes()
        with store.connect(write=True) as db:
            doc_id = insert_document(db, store, "demo", name, data)
            store_pdf(store, "demo", data)
        pipeline.process("demo", doc_id)
        ids[name] = doc_id
    return store, fake, ids


def test_index_embeds_and_sets_indexed(library):
    store, fake, ids = library
    indexer = Indexer(store, IlmuWrapper(fake, store, "demo"))
    n = indexer.index("demo")
    assert n > 0
    with store.connect() as db:
        status = db.execute("SELECT status FROM documents WHERE id = ?",
                            (ids["s01_reported_mlj_star_pages.pdf"],
                             )).fetchone()
        embedded = db.execute("SELECT COUNT(*) FROM embeddings"
                              ).fetchone()[0]
    assert status["status"] == "indexed"
    assert embedded == n


def test_search_finds_content(library):
    store, fake, ids = library
    Indexer(store, IlmuWrapper(fake, store, "demo")).index("demo")
    s = Search(store, IlmuWrapper(fake, store, "demo"))
    hits = s.search("demo", "fraud unravels everything")
    assert hits
    assert any(h.case_name and "Fictional Pioneer" in h.case_name
               for h in hits)
    # every hit's document is in the library (anti-goal: never invent)
    with store.connect() as db:
        known = {r["id"] for r in db.execute(
            "SELECT id FROM documents WHERE workspace_id = 'demo'")}
    assert all(h.document_id in known for h in hits)


def test_search_tag_hits_rank_first(library):
    """§16.3: tag matches rank above content hits ('where it lives' first).
    Tagged documents appear at the top of the results."""
    store, fake, ids = library
    s = Search(store, IlmuWrapper(fake, store, "demo"))
    hits = s.search("demo", "Fraud")
    assert hits
    # the first hit's document carries the matching *topic* tag (the
    # "where it lives" facet; court tags from R19 may also be present)
    first_doc = hits[0].document_id
    with store.connect() as db:
        rows = db.execute(
            "SELECT t.name FROM document_tags dt JOIN tags t"
            " ON t.id = dt.tag_id WHERE dt.document_id = ?"
            " AND t.facet = 'topic'",
            (first_doc,)).fetchall()
    assert rows and any(
        "fraud" in r["name"].lower() for r in rows)


def test_tag_search_needs_whole_topic_name(library):
    """Claude clean-up (R15): a tag hit needs a whole topic (or own)
    tag name in the query — one shared word is not enough, and court /
    year / language tags are never tag hits."""
    store, fake, ids = library
    s = Search(store, IlmuWrapper(fake, store, "demo"))
    # 'High Court' is a court tag on the fixtures; 'aside' is one word
    # of the catchword topic 'Setting aside'
    assert s._tag_search("demo", "which High Court decided this", 20) == []
    assert s._tag_search("demo", "aside", 20) == []
    hits = s._tag_search("demo", "cases on fraud", 20)
    assert hits
    # the snippet is a real passage, never a bare page number
    assert all(len(h.snippet.strip()) >= 40 for h in hits)


def test_one_word_topic_does_not_hijack_a_long_question(library):
    """Claude clean-up: a one-word topic ('Fraud') answers a short,
    browse-style query, not a long question that merely contains the
    word; the tag hit's snippet is a passage that mentions the topic."""
    store, fake, ids = library
    s = Search(store, IlmuWrapper(fake, store, "demo"))
    assert s._tag_search(
        "demo", "was the earlier judgment obtained by fraud on the court",
        20) == []
    hits = s._tag_search("demo", "fraud cases", 20)
    assert hits and all("fraud" in h.snippet.lower() for h in hits)


def test_search_no_tag_match_still_finds_content(library):
    """Without tag hits the content path runs and still returns results."""
    store, fake, ids = library
    s = Search(store, IlmuWrapper(fake, store, "demo"))
    hits = s.search("demo", "guarantee enforceability")
    assert hits


def test_search_never_returns_other_workspace(library):
    """Scoped: a real-workspace document id can never appear in demo hits."""
    store, fake, ids = library
    Indexer(store, IlmuWrapper(fake, store, "demo")).index("demo")
    s = Search(store, IlmuWrapper(fake, store, "demo"))
    hits = s.search("demo", "fraud")
    with store.connect() as db:
        real_ids = {r["id"] for r in db.execute(
            "SELECT id FROM documents WHERE workspace_id = 'real'")}
    assert all(h.document_id not in real_ids for h in hits)


def test_rrf_fusion():
    assert _rrf([[10, 11, 12], [11, 13]])[0] == 11   # in both lists
    assert _rrf([]) == []
    assert _rrf([[5]]) == [5]


def test_file_card(library):
    store, fake, ids = library
    doc_id = ids["s01_reported_mlj_star_pages.pdf"]
    card = FileCard(store).card("demo", doc_id)
    assert card["case_name"] and "Fictional Pioneer" in card["case_name"]
    assert "ANV-TEST 381" in card["citation"]
    facets = {t["facet"] for t in card["tags"]}
    assert "topic" in facets
    assert card["authority_for"], "Held propositions expected"
    for a in card["authority_for"]:
        assert a["pinpoint"] and a["passage_id"]
    # cites: s01 refers to Fictional Trader (s02's citation) — matched?
    names = " ".join(c["case_name"] or "" for c in card["cites"])
    assert names  # table present; matching covered in pipeline tests


def test_file_card_cited_by(library):
    """s02 cites s01 → s01's card shows cited_by including s02."""
    store, fake, ids = library
    s01 = ids["s01_reported_mlj_star_pages.pdf"]
    s02 = ids["s02_mlju_paragraphs.pdf"]
    # process s02 first so its citation can match s01
    pipeline = ReaderPipeline(store, IlmuWrapper(FakeIlmuClient(), store,
                                                 "demo"))
    pipeline.process("demo", s02)
    card = FileCard(store).card("demo", s01)
    cited_by_ids = {c["document_id"] for c in card["cited_by"]}
    assert s02 in cited_by_ids


def test_file_card_404(client):
    r = client.get("/api/demo/documents/999")
    assert r.status_code == 404


# -- file card for non-judgment documents (letters, notices) ---------------------


@pytest.fixture()
def client_letter(store):
    """A client letter through the real pipeline: kind 'client', a
    reader_json summary, a client tag and one proposed event."""
    from anv.reader.tags import ensure_tag, tag_document

    data = (FIXTURES / "s01_reported_mlj_star_pages.pdf").read_bytes()
    with store.connect(write=True) as db:
        doc_id = insert_document(db, store, "demo",
                                 "meeting_letter_2027.pdf", data)
        store_pdf(store, "demo", data)
        db.execute(
            "UPDATE documents SET kind = 'client',"
            " doc_type = 'client_letter', status = 'processed',"
            " reader_json = ? WHERE id = ?",
            (json.dumps({"summary": "Meeting about the witness"
                         " statements. Bring the originals."}),
             doc_id))
        tag_id = ensure_tag(db, "demo", "client", "Fiksyen Trading Sdn Bhd")
        tag_document(db, doc_id, tag_id, source="ai")
        db.execute(
            "INSERT INTO events (workspace_id, kind, title, starts_at,"
            " ends_at, location, summary, source_document_id, status)"
            " VALUES ('demo', 'meeting', 'Client meeting',"
            " '2027-01-05T15:00:00+08:00',"
            " '2027-01-05T16:00:00+08:00', 'Fiksyen office',"
            " 'Witness statements.', ?, 'proposed')", (doc_id,))
        db.execute(
            "INSERT INTO events (workspace_id, kind, title, starts_at,"
            " source_document_id, status)"
            " VALUES ('demo', 'hearing', 'Removed hearing',"
            " '2027-02-01T09:00:00+08:00', ?, 'removed')", (doc_id,))
    return store, doc_id


def test_file_card_client_letter(client_letter):
    """The card for a client letter: the title is the file name (no
    extension, underscores as spaces), the reader summary is returned
    masked, and this file's non-removed events are listed."""
    store, doc_id = client_letter
    card = FileCard(store).card("demo", doc_id)
    assert card["doc_type"] == "client_letter"
    assert card["title"] == "meeting letter 2027"
    assert "witness statements" in (card["file_summary"] or "")
    assert card["events"] and len(card["events"]) == 1   # removed one gone
    ev = card["events"][0]
    assert set(ev) >= {"id", "kind", "title", "starts_at", "location",
                       "status"}
    assert ev["title"] == "Client meeting" and ev["status"] == "proposed"
    # existing fields kept
    assert card["case_name"] is None
    assert card["status"] == "processed"
    assert any(t["facet"] == "client" for t in card["tags"])


def test_file_card_client_letter_via_api(client_letter, client):
    store, doc_id = client_letter
    r = client.get(f"/api/demo/documents/{doc_id}")
    assert r.status_code == 200
    body = r.json()
    assert body["doc_type"] == "client_letter"
    assert body["title"] == "meeting letter 2027"
    assert body["file_summary"]
    assert body["events"][0]["title"] == "Client meeting"


def test_file_card_client_letter_masks_ids(store):
    """An IC number inside a reader_json summary never reaches the card
    unmasked (competition rule §16.2)."""
    data = (FIXTURES / "s01_reported_mlj_star_pages.pdf").read_bytes()
    with store.connect(write=True) as db:
        doc_id = insert_document(db, store, "demo", "note.pdf", data)
        store_pdf(store, "demo", data)
        db.execute(
            "UPDATE documents SET kind = 'client',"
            " doc_type = 'client_letter', status = 'processed',"
            " reader_json = ? WHERE id = ?",
            (json.dumps({"summary": "Met the client, IC 991231-99-0001,"
                         " at his office."}), doc_id))
    card = FileCard(store).card("demo", doc_id)
    assert "991231" not in card["file_summary"]
    assert "[IC]" in card["file_summary"]


def test_file_card_judgment_unchanged(library):
    """The judgment card keeps its shape (title falls back to the case
    name; no events, no file_summary)."""
    store, fake, ids = library
    doc_id = ids["s01_reported_mlj_star_pages.pdf"]
    card = FileCard(store).card("demo", doc_id)
    assert card["doc_type"] == "judgment"
    assert card["title"] == card["case_name"]
    assert "Fictional Pioneer" in card["title"]
    assert card["events"] == []
    assert card["file_summary"] is None
    assert card["authority_for"]


def test_brief_endpoint(library, client):
    store, fake, ids = library
    Indexer(store, IlmuWrapper(fake, store, "demo")).index("demo")
    r = client.post("/api/demo/brief",
                    json={"question": "When may a judgment be set aside"
                                      " for fraud?"})
    assert r.status_code == 200
    body = r.json()
    assert body["columns"]["for"]
    assert isinstance(body["principles"], list)


def test_brief_drops_unverified_passage_ids(library):
    """A model line citing an unknown passage id is dropped (§16.5)."""
    store, fake, ids = library
    Indexer(store, IlmuWrapper(fake, store, "demo")).index("demo")
    fake.chat_response = fake._chat_response(json.dumps({
        "principles": [{"text": "Fraud unravels everything.",
                        "passage_ids": [99999]}],
        "for": [{"text": "A judgment may be set aside.",
                 "passage_ids": [1]}],
        "against": [],
        "label_for": "Supports your position",
        "label_against": "Against your position",
    }))
    b = Brief(store, IlmuWrapper(fake, store, "demo"))
    result = b.brief("demo", "setting aside judgment obtained by fraud")
    assert result["principles"] == []      # unknown id → dropped
    # for-column items keep only sources that exist
    for item in result["for"]:
        for src in item["sources"]:
            assert src["passage_id"] != 99999


def test_brief_sources_carry_document_id(library):
    """R14: every brief source's document_id is a real int (the passage's
    own document), so 'Show me' chips link to real documents."""
    store, fake, ids = library
    Indexer(store, IlmuWrapper(fake, store, "demo")).index("demo")
    # pick a real passage id from the demo workspace (not hard-coded)
    with store.connect() as db:
        row = db.execute(
            "SELECT p.id, p.document_id FROM paragraphs p"
            " JOIN documents d ON d.id = p.document_id"
            " WHERE d.workspace_id = 'demo' ORDER BY p.id LIMIT 1"
        ).fetchone()
    passage_id, expected_doc_id = row["id"], row["document_id"]

    fake.chat_response = fake._chat_response(json.dumps({
        "principles": [],
        "for": [{"text": "A judgment may be set aside for fraud.",
                 "passage_ids": [passage_id]}],
        "against": [],
        "label_for": "Supports your position",
        "label_against": "Against your position",
    }))
    b = Brief(store, IlmuWrapper(fake, store, "demo"))
    result = b.brief("demo", "setting aside judgment obtained by fraud")
    assert result["for"], "expected at least one for-column item"
    for item in result["for"]:
        for src in item["sources"]:
            assert isinstance(src["document_id"], int), \
                f"document_id must be an int, got {src['document_id']!r}"
            assert src["document_id"] == expected_doc_id


def test_brief_quote_verified_verbatim(library):
    """Every quote is found verbatim in the passage (§8.3 step 7)."""
    from anv.library.card import _verified_quote
    passage = "The fraud exception is narrow. A mere assertion fails."
    text = 'As stated: "The fraud exception is narrow." — indeed.'
    quote = _verified_quote(text, passage)
    assert quote == "The fraud exception is narrow."
    # no quoted span → falls back to the passage's own first sentence
    fallback = _verified_quote("no quotes here", passage)
    assert "The fraud exception is narrow" in fallback


def test_brief_landmark_from_db(library):
    store, fake, ids = library
    # s02, s04, s05 all cite s01 → s01 is the landmark
    b = Brief(store, IlmuWrapper(fake, store, "demo"))
    result = b.brief("demo", "fraud")
    landmarks = result["landmark"]
    assert landmarks
    top = landmarks[0]
    assert top["case_name"] and "Fictional Pioneer" in top["case_name"]
    assert top["cited_by"] >= 2


def test_passages_endpoint(library, client):
    store, fake, ids = library
    doc_id = ids["s03_reported_mlj_star_and_paras.pdf"]
    r = client.get(f"/api/demo/documents/{doc_id}/passages")
    assert r.status_code == 200
    rows = r.json()
    assert any(p["para_no"] == 2 for p in rows)
    r = client.get(f"/api/demo/documents/{doc_id}/passages?focus="
                   f"{rows[0]['passage_id']}")
    assert r.json()[0]["highlight"] is True


def test_search_endpoint_shape(library, client):
    store, fake, ids = library
    Indexer(store, IlmuWrapper(fake, store, "demo")).index("demo")
    r = client.get("/api/demo/search", params={"q": "guarantee fraud"})
    assert r.status_code == 200
    for hit in r.json():
        for key in ("document_id", "case_name", "citation", "snippet",
                    "pinpoint", "passage_id", "score"):
            assert key in hit


def test_distractors_rank_below_real_matches(library):
    """§18: cases mentioning a topic only in passing stay in the library;
    search must rank real matches above them."""
    store, fake, ids = library
    Indexer(store, IlmuWrapper(fake, store, "demo")).index("demo")
    s = Search(store, IlmuWrapper(fake, store, "demo"))
    # every fixture is 'about' fraud except s05 (mentions it via a
    # citation only) — a real match must outrank that distractor
    hits = s.search("demo", "fraud unravels everything set aside")
    assert hits
    distractor_doc = ids["s05_mlju_fully_bm.pdf"]
    real_docs = {ids["s01_reported_mlj_star_pages.pdf"],
                 ids["s04_reported_mlj_paras_no_star.pdf"]}
    distractor_rank = min(
        (i for i, h in enumerate(hits)
         if h.document_id == distractor_doc), default=99)
    real_ranks = [i for i, h in enumerate(hits)
                  if h.document_id in real_docs]
    if distractor_rank < 99 and real_ranks:
        assert distractor_rank > min(real_ranks), \
            "distractor outranks a real match"
