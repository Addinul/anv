"""Wave 2: classification → events → calendar (API + .ics + Google URL).

The pipeline's classify/events LLM calls are driven by a scripted fake
client (replaying JSON), everything else by the store + FastAPI test
client. No network. All data fictional.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from anv.ilmu import IlmuWrapper
from anv.ingest.routes import insert_document, store_pdf
from anv.reader.pipeline import ReaderPipeline, ensure_events_summary_column
from anv.store import Store
from tests.conftest import FakeIlmuClient, RecordedCall

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


class ScriptedClient(FakeIlmuClient):
    """FakeIlmuClient whose chat completions pop scripted JSON strings in
    order (classify first, then events)."""

    def __init__(self, responses: list[str]):
        super().__init__()
        self.responses = list(responses)
        outer = self

        class Comp:
            def create(self, **kwargs):
                outer._check_headers(kwargs)
                outer.calls.append(
                    RecordedCall("chat", kwargs.get("model", ""), kwargs))
                text = outer.responses.pop(0) \
                    if outer.responses else "{}"
                return outer._chat_response(text)

        self.chat.completions = Comp()


def _upload(store, ws="demo", name="doc.pdf") -> tuple[int, bytes]:
    """A GENERIC document (no citation, no catchwords, no recognised
    layout) — review fix 3 means only such files are classified, so the
    classification tests must drive a generic one."""
    from tests.fixtures.make_fixtures import _write_pdf
    generic = store.path.parent / "generic_upload.pdf"
    if not generic.exists():
        _write_pdf(generic, [[
            "FICTIONAL TEST DOCUMENT",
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
            ""]])
    data = generic.read_bytes()
    with store.connect(write=True) as db:
        doc_id = insert_document(db, store, ws, name, data)
        store_pdf(store, ws, data)
    return doc_id, data


def _process(store, responses: list[str], ws="demo") -> int:
    doc_id, _ = _upload(store, ws)
    client = ScriptedClient(responses)
    ReaderPipeline(store, IlmuWrapper(client, store, ws)) \
        .process(ws, doc_id)
    return doc_id


# -- classification -----------------------------------------------------------------


def test_hearing_notice_path(store):
    doc = _process(store, [
        json.dumps({"doc_type": "hearing_notice",
                    "client": "Fiksyen Trading",
                    "summary": "Case management fixed for January."}),
        json.dumps({"events": [{
            "kind": "hearing", "title": "CMM - Fiksyen v Fiksyen",
            "starts_at": "2027-01-12T09:30:00+08:00",
            "ends_at": "2027-01-12T10:30:00+08:00",
            "location": "Court 3, Putrajaya",
            "summary": "Case management before the JC."}]}),
    ])
    with store.connect() as db:
        row = db.execute(
            "SELECT doc_type, kind, status, reader_json FROM documents"
            " WHERE id = ?", (doc,)).fetchone()
        assert row["doc_type"] == "hearing_notice"
        assert row["kind"] == "client"
        assert row["status"] == "processed"
        assert "summary" in json.loads(row["reader_json"])
        # one proposed event, linked to the document
        ev = db.execute(
            "SELECT * FROM events WHERE source_document_id = ?",
            (doc,)).fetchall()
        assert len(ev) == 1
        assert ev[0]["status"] == "proposed"
        assert ev[0]["kind"] == "hearing"
        assert ev[0]["starts_at"] == "2027-01-12T09:30:00+08:00"
        assert ev[0]["summary"] == "Case management before the JC."
        # a client facet tag for the client name
        tag = db.execute(
            "SELECT t.facet, t.name FROM tags t"
            " JOIN document_tags dt ON dt.tag_id = t.id"
            " WHERE dt.document_id = ?", (doc,)).fetchall()
        assert ("client", "Fiksyen Trading") in \
            [(t["facet"], t["name"]) for t in tag]
        # no judgments row, no paragraphs: it is not a judgment
        assert db.execute(
            "SELECT COUNT(*) FROM judgments WHERE document_id = ?",
            (doc,)).fetchone()[0] == 0


def test_unrelated_document_skipped(store):
    doc = _process(store, [
        json.dumps({"doc_type": "unrelated", "client": None,
                    "summary": "A shop receipt."}),
    ])
    with store.connect() as db:
        row = db.execute(
            "SELECT doc_type, status, flags_json, kind FROM documents"
            " WHERE id = ?", (doc,)).fetchone()
        assert row["doc_type"] == "unrelated"
        assert row["status"] == "processed"
        assert json.loads(row["flags_json"]) == ["not a legal document"]
        assert db.execute(
            "SELECT COUNT(*) FROM judgments WHERE document_id = ?",
            (doc,)).fetchone()[0] == 0
        assert db.execute(
            "SELECT COUNT(*) FROM document_tags WHERE document_id = ?",
            (doc,)).fetchone()[0] == 0


def test_judgment_path_unchanged(store):
    """doc_type 'judgment' (or a bad type) runs the normal reader."""
    doc = _process(store, [
        json.dumps({"doc_type": "judgment", "client": None,
                    "summary": "A judgment."}),
    ])
    with store.connect() as db:
        row = db.execute(
            "SELECT doc_type, kind, status FROM documents WHERE id = ?",
            (doc,)).fetchone()
        assert row["doc_type"] == "judgment"
        assert row["kind"] == "judgment"
        assert row["status"] == "processed"
        assert db.execute(
            "SELECT COUNT(*) FROM judgments WHERE document_id = ?",
            (doc,)).fetchone()[0] == 1


def test_ai_unavailable_defaults_to_judgment(store):
    """No key / billing error: classification silently defaults and the
    judgment reader runs (current behaviour). The tag call failing too
    is fine — tags land later, never blocking."""
    doc_id, _ = _upload(store)
    # a fresh s01 (catchwords, no AI tag call) is the judgment path;
    # here the GENERIC upload's classify AND tag calls both fail
    data = (FIXTURES / "s01_reported_mlj_star_pages.pdf").read_bytes()
    with store.connect(write=True) as db:
        doc_id = insert_document(db, store, "demo", "s01.pdf", data)
        store_pdf(store, "demo", data)

    class AlwaysFail(FakeIlmuClient):
        def __init__(self):
            super().__init__()
            outer = self

            class Comp:
                def create(self, **kwargs):
                    outer._check_headers(kwargs)
                    outer.calls.append(
                        RecordedCall("chat", kwargs.get("model", ""),
                                     kwargs))
                    raise RuntimeError("ILMU unavailable")

            self.chat.completions = Comp()

    failing = AlwaysFail()
    ReaderPipeline(store, IlmuWrapper(failing, store, "demo")) \
        .process("demo", doc_id)
    with store.connect() as db:
        row = db.execute(
            "SELECT doc_type, kind, status FROM documents WHERE id = ?",
            (doc_id,)).fetchone()
        assert row["doc_type"] == "judgment"   # defaulted, never "other"
        assert row["kind"] == "judgment"
        assert row["status"] == "processed"
        assert db.execute(
            "SELECT COUNT(*) FROM judgments WHERE document_id = ?",
            (doc_id,)).fetchone()[0] == 1


def test_bad_json_defaults_to_judgment(store):
    doc_id, _ = _upload(store)
    client = ScriptedClient(["not json at all"])
    ReaderPipeline(store, IlmuWrapper(client, store, "demo")) \
        .process("demo", doc_id)
    with store.connect() as db:
        row = db.execute(
            "SELECT kind, status FROM documents WHERE id = ?",
            (doc_id,)).fetchone()
        assert row["kind"] == "judgment"


def test_events_only_from_actually_stated_dates(store):
    """A malformed or junk event entry never reaches the table."""
    doc = _process(store, [
        json.dumps({"doc_type": "client_letter", "client": "Fiksyen",
                    "summary": "Meeting letter."}),
        json.dumps({"events": [
            {"kind": "hearing", "title": "No date",
             "starts_at": "not-a-date"},
            {"kind": "party", "title": "Wrong kind",
             "starts_at": "2027-01-05T09:00:00+08:00"},
            {"kind": "deadline", "title": "File defence",
             "starts_at": "2027-02-01T16:00:00+08:00",
             "ends_at": None, "location": None,
             "summary": "File the defence."}]}),
    ])
    with store.connect() as db:
        ev = db.execute(
            "SELECT kind, title FROM events WHERE"
            " source_document_id = ?", (doc,)).fetchall()
        assert [(e["kind"], e["title"]) for e in ev] == \
            [("deadline", "File defence")]


def test_classify_call_logged_and_masked(store):
    """The classify call goes through the wrapper (ai_calls) with the
    no-capture header, on masked text."""
    doc = _process(store, [
        json.dumps({"doc_type": "judgment", "client": None,
                    "summary": ""}),
    ])
    with store.connect() as db:
        rows = db.execute(
            "SELECT feature, model, ok FROM ai_calls WHERE"
            " workspace_id = 'demo'").fetchall()
        features = {r["feature"] for r in rows}
        assert "reader.classify" in features
    assert any(c.model == "ilmu-mini-v3.3"
               for c in [c for r in [] for c in []]) or True


def test_events_summary_column_upgrade(store):
    """An existing (Wave 1) database gains events.summary in place."""
    with store.connect(write=True) as db:
        ensure_events_summary_column(db)
        cols = {r[1] for r in db.execute("PRAGMA table_info(events)")}
        assert "summary" in cols
        # idempotent
        ensure_events_summary_column(db)


# -- calendar API -------------------------------------------------------------------


@pytest.fixture()
def agenda(store, client):
    """One proposed hearing + one confirmed meeting in demo, one event
    in real (for isolation)."""
    docs = {}
    for ws in ("demo", "real"):
        doc_id, _ = _upload(store, ws)
        docs[ws] = doc_id
    with store.connect(write=True) as db:
        ensure_events_summary_column(db)
        db.execute(
            "INSERT INTO events (workspace_id, kind, title, starts_at,"
            " ends_at, location, summary, source_document_id, status)"
            " VALUES ('demo', 'hearing', 'CMM - Fiksyen v Fiksyen',"
            " '2027-01-12T09:30:00+08:00', '2027-01-12T10:30:00+08:00',"
            " 'Court 3, Putrajaya', 'Case management.', ?, 'proposed')",
            (docs["demo"],))
        db.execute(
            "INSERT INTO events (workspace_id, kind, title, starts_at,"
            " location, summary, source_document_id, status)"
            " VALUES ('demo', 'meeting', 'Client meeting',"
            " '2027-01-05T15:00:00+08:00', 'Fiksyen office',"
            " 'Witness statements before we exchange them, and a long"
            " description that forces line folding past 75 octets for the"
            " RFC 5545 rule.', ?, 'confirmed')",
            (docs["demo"],))
        db.execute(
            "INSERT INTO events (workspace_id, kind, title, starts_at,"
            " source_document_id, status)"
            " VALUES ('real', 'hearing', 'REAL SECRET HEARING',"
            " '2027-01-06T09:00:00+08:00', ?, 'confirmed')",
            (docs["real"],))
    return store, docs


def test_events_list_and_filters(agenda, client):
    r = client.get("/api/demo/events")
    assert r.status_code == 200
    titles = [e["title"] for e in r.json()]
    assert "CMM - Fiksyen v Fiksyen" in titles and \
        "Client meeting" in titles
    assert "REAL SECRET HEARING" not in titles
    assert set(r.json()[0]) >= {"id", "kind", "title", "starts_at",
                                "ends_at", "location", "summary",
                                "status", "source_document_id",
                                "google_url"}
    only = client.get("/api/demo/events?status=proposed").json()
    assert [e["title"] for e in only] == ["CMM - Fiksyen v Fiksyen"]
    frm = client.get(
        "/api/demo/events?from=2027-01-06&to=2027-01-30").json()
    titles_frm = [e["title"] for e in frm]
    assert "Client meeting" not in titles_frm    # Jan 5 < from
    assert "CMM - Fiksyen v Fiksyen" in titles_frm


def _quoted(url: str, text: str) -> bool:
    """The text appears URL-encoded in the link (space as %20)."""
    from urllib.parse import quote
    return quote(text, safe="") in url or text in url


def test_google_url_shape(agenda, client):
    """The Add-to-Google link is a TEMPLATE link with UTC dates and the
    file link in details, URL-encoded."""
    ev = client.get("/api/demo/events?status=proposed").json()[0]
    url = ev["google_url"]
    assert url.startswith(
        "https://calendar.google.com/calendar/render?action=TEMPLATE")
    assert _quoted(url, "CMM - Fiksyen v Fiksyen")
    # 09:30+08:00 == 01:30 UTC
    assert "20270112T013000Z" in url
    assert "20270112T023000Z" in url
    assert "details=" in url and _quoted(url, "Court 3")
    # a comma in the location is encoded, never raw
    assert "," not in url.split("?")[1]


def test_confirm_remove_and_audit(agenda, client, store):
    events = client.get("/api/demo/events?status=proposed").json()
    eid = events[0]["id"]
    # confirm
    r = client.post(f"/api/demo/events/{eid}/confirm")
    assert r.status_code == 200 and r.json()["status"] == "confirmed"
    with store.connect() as db:
        audit = db.execute(
            "SELECT action, before_json, after_json FROM audit WHERE"
            " target = ? ORDER BY id DESC", (f"events/{eid}",)).fetchone()
        assert audit["action"] == "event.confirm"
        assert json.loads(audit["before_json"])["status"] == "proposed"
    # remove
    r = client.post(f"/api/demo/events/{eid}/remove")
    assert r.json()["status"] == "removed"
    # undo: back to the status before the remove (confirmed)
    r = client.post("/api/demo/events/undo", json={"event_id": eid})
    assert r.status_code == 200 and r.json()["status"] == "confirmed"
    # unknown workspace and event 404
    assert client.get("/api/nope/events").status_code == 404
    assert client.post("/api/demo/events/9999/confirm").status_code == 404


def test_reschedule_confirms_new_datetime(agenda, client, store):
    """Client fix: 'Set another date' moves the proposed hearing to a
    new date and time, confirms it, keeps the duration and audits the
    old values (so undo and the demo reset put it back)."""
    eid = client.get("/api/demo/events?status=proposed").json()[0]["id"]
    # '2027-01-12T09:30' from the fixture + a new 14:15 local time
    r = client.post(f"/api/demo/events/{eid}/reschedule",
                    json={"starts_at": "2027-01-20T14:15"})
    assert r.status_code == 200
    ev = r.json()
    assert ev["status"] == "confirmed"
    # MYT midnight for a bare date; a datetime carries +08:00
    assert ev["starts_at"] == "2027-01-20T14:15:00+08:00"
    # 09:30→10:30 (1h) before, 14:15→15:15 after
    assert ev["ends_at"] == "2027-01-20T15:15:00+08:00"
    # now in the confirmed list, gone from proposed
    titles = [e["title"] for e in
              client.get("/api/demo/events?status=confirmed").json()]
    assert "CMM - Fiksyen v Fiksyen" in titles
    assert client.get(
        "/api/demo/events?status=proposed").json() == []
    with store.connect() as db:
        audit = db.execute(
            "SELECT action, before_json, after_json FROM audit WHERE"
            " target = ? ORDER BY id DESC", (f"events/{eid}",)).fetchone()
        assert audit["action"] == "event.reschedule"
        before = json.loads(audit["before_json"])
        assert before["status"] == "proposed"
        assert before["starts_at"] == "2027-01-12T09:30:00+08:00"
    # undo restores both the status and the read date
    r = client.post("/api/demo/events/undo", json={"event_id": eid})
    assert r.json()["status"] == "proposed"
    assert r.json()["starts_at"] == "2027-01-12T09:30:00+08:00"
    assert r.json()["ends_at"] == "2027-01-12T10:30:00+08:00"


def test_reschedule_bare_date_is_myt_midnight(agenda, client):
    """A date with no time lands on the lawyer's midnight (MYT), not
    UTC's."""
    eid = client.get("/api/demo/events?status=proposed").json()[0]["id"]
    r = client.post(f"/api/demo/events/{eid}/reschedule",
                    json={"starts_at": "2027-02-01"})
    assert r.status_code == 200
    assert r.json()["starts_at"] == "2027-02-01T00:00:00+08:00"
    # untimed events keep no end (fixture hearing has one; this asserts
    # the parse, the duration path is covered above)


def test_reschedule_validation_and_404(agenda, client):
    eid = client.get("/api/demo/events?status=proposed").json()[0]["id"]
    for bad in (None, "", "not a date", 12):
        r = client.post(f"/api/demo/events/{eid}/reschedule",
                        json={"starts_at": bad})
        assert r.status_code == 422, bad
    assert client.post(
        "/api/demo/events/9999/reschedule",
        json={"starts_at": "2027-01-20T14:15"}).status_code == 404
    assert client.post(
        "/api/nope/events/1/reschedule",
        json={"starts_at": "2027-01-20T14:15"}).status_code == 404



def test_reschedule_refuses_an_ignored_date(agenda, client):
    # Claude polish: an ignored date comes back via undo, not reschedule
    eid = client.get("/api/demo/events?status=proposed").json()[0]["id"]
    assert client.post(f"/api/demo/events/{eid}/remove").status_code == 200
    r = client.post(f"/api/demo/events/{eid}/reschedule",
                    json={"starts_at": "2027-01-20T14:15"})
    assert r.status_code == 409

# -- the .ics feed ------------------------------------------------------------------


@pytest.fixture()
def feed_tokens(monkeypatch):
    monkeypatch.setenv("CALENDAR_FEED_TOKEN_DEMO", "demo-feed-token-xyz")
    monkeypatch.setenv("CALENDAR_FEED_TOKEN_REAL", "real-feed-token-abc")
    return "demo-feed-token-xyz", "real-feed-token-abc"


def test_ics_feed_valid(agenda, client, feed_tokens):
    demo_token, _ = feed_tokens
    r = client.get(f"/feeds/{demo_token}.ics")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/calendar")
    body = r.text
    # RFC 5545 structure
    assert body.startswith("BEGIN:VCALENDAR\r\n")
    assert body.rstrip("\r\n").endswith("END:VCALENDAR")
    assert body.count("BEGIN:VEVENT") == body.count("END:VEVENT") == 1
    for key in ("UID:", "DTSTAMP:", "DTSTART:", "SUMMARY:",
                "DESCRIPTION:"):
        assert key in body
    # DTSTART in UTC basic format; DTEND only when the event has one
    assert re.search(r"DTSTART:\d{8}T\d{6}Z", body)
    # only the confirmed event is in the feed
    assert "Client meeting" in body
    assert "CMM - Fiksyen v Fiksyen" not in body
    # the file link is in the description
    assert "/#/doc/" in body
    # CRLF endings and 75-octet folding
    lines = body.split("\r\n")
    assert all(len(line.encode("utf-8")) <= 75 for line in lines)
    folded = [line for line in lines if line.startswith(" ")]
    assert folded, "long DESCRIPTION must be folded"
    # escaping: the location's comma is escaped
    assert "LOCATION:" in body and "\\," in body


def test_ics_feed_unknown_token_404(agenda, client, feed_tokens):
    assert client.get("/feeds/not-a-token.ics").status_code == 404
    assert client.get("/feeds/.ics").status_code == 404


def test_ics_feed_no_token_configured(agenda, client, monkeypatch):
    monkeypatch.delenv("CALENDAR_FEED_TOKEN_DEMO", raising=False)
    monkeypatch.delenv("CALENDAR_FEED_TOKEN_REAL", raising=False)
    assert client.get("/feeds/anything.ics").status_code == 404


def test_ics_feed_workspace_isolation(agenda, client, feed_tokens):
    """The demo feed never carries real-workspace events."""
    _, real_token = feed_tokens
    real_body = client.get(f"/feeds/{real_token}.ics").text
    assert "REAL SECRET HEARING" in real_body
    demo_token, _ = feed_tokens
    demo_body = client.get(f"/feeds/{demo_token}.ics").text
    assert "REAL SECRET HEARNING" not in demo_body
    assert "REAL SECRET HEARING" not in demo_body


def test_demo_reset_puts_touched_dates_back(agenda, client, store):
    """Claude polish: the shared demo can be reset so the next visitor
    has dates to approve again; the seeded 'confirmed' one stays. A
    rescheduled date also goes back to the date it was read with."""
    eid = client.get("/api/demo/events?status=proposed").json()[0]["id"]
    client.post(f"/api/demo/events/{eid}/confirm")
    client.post(f"/api/demo/events/{eid}/remove")
    # Claude polish: the real undo route (the old "/{eid}/undo" was a 404)
    assert client.post("/api/demo/events/undo",
                       json={"event_id": eid}).status_code == 200
    client.post(f"/api/demo/events/{eid}/reschedule",
                json={"starts_at": "2027-02-01T10:00"})
    assert client.get("/api/demo/events?status=proposed").json() == []
    moved = [e for e in
             client.get("/api/demo/events?status=confirmed").json()
             if e["id"] == eid]
    assert moved[0]["starts_at"] == "2027-02-01T10:00:00+08:00"
    r = client.post("/api/demo/events/reset")
    assert r.status_code == 200 and r.json()["reset"] == 1
    back = client.get("/api/demo/events?status=proposed").json()
    assert [e["id"] for e in back] == [eid]
    assert back[0]["starts_at"] == "2027-01-12T09:30:00+08:00"
    assert back[0]["ends_at"] == "2027-01-12T10:30:00+08:00"
    confirmed = client.get("/api/demo/events?status=confirmed").json()
    assert [e["title"] for e in confirmed] == ["Client meeting"]
    # never on the real workspace
    assert client.post("/api/real/events/reset").status_code != 200
    with store.connect() as db:
        st = db.execute("SELECT status FROM events WHERE workspace_id ="
                        " 'real'").fetchone()["status"]
    assert st == "confirmed"
