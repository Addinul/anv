"""Today summary + digests (Claude polish, 7 Dec). Synthetic rows only.

The folders are the law-area roll-up (review fix 5): the same folders
the laptop mirror shows. Roots that match nothing become their own
folder, so the synthetic "Area Two" root still appears under its own
name — but a small test law_areas file pins the mapping: "Area One"
rolls into "Evidence", proving the roll-up really runs."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from anv.digest import build_today, compose, run_digest
from anv.organiser.areas import reset_cache
from anv.reader.tags import ensure_tag, tag_document

NOW = datetime(2099, 1, 5, 0, 30, tzinfo=timezone.utc)   # 8:30am MYT

# a tiny law-area map: "Area One" is a keyword of the Evidence folder
_LAW_AREAS = [{"folder": "Evidence", "match": ["Area One"]}]


@pytest.fixture(autouse=True)
def _law_areas(tmp_path, monkeypatch):
    path = tmp_path / "law_areas.json"
    path.write_text(json.dumps(_LAW_AREAS), encoding="utf-8")
    monkeypatch.setenv("ANV_LAW_AREAS", str(path))
    reset_cache()
    yield
    reset_cache()


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _doc(db, ws, name, created, *, status="indexed", sender=None,
         case_name=None, citation=None):
    cur = db.execute(
        "INSERT INTO documents (workspace_id, kind, original_name, sha256,"
        " status, sender, created_at) VALUES (?,?,?,?,?,?,?)",
        (ws, "judgment", name, "0" * 64, status, sender, _iso(created)))
    if case_name:
        db.execute("INSERT INTO judgments (document_id, case_name, citation)"
                   " VALUES (?,?,?)", (cur.lastrowid, case_name, citation))
    return cur.lastrowid


def _topic(db, ws, doc_id, *path):
    parent = None
    for name in path:
        parent = ensure_tag(db, ws, "topic", name, parent_id=parent)
        tag_document(db, doc_id, parent, source="headnote")


@pytest.fixture()
def seeded(store):
    with store.connect(write=True) as db:
        old = _doc(db, "demo", "old.pdf", NOW - timedelta(days=3),
                   case_name="Alpha v Beta", citation="[2099] ANV-TEST 1")
        _topic(db, "demo", old, "Area One", "Sub One")
        for i in range(3):
            d = _doc(db, "demo", f"n{i}.pdf", NOW - timedelta(hours=2),
                     sender="Addin", case_name=f"Gamma {i} v Delta",
                     citation=f"[2099] ANV-TEST {10 + i}")
            _topic(db, "demo", d, "Area One", "Sub Two")
        ic = _doc(db, "demo", "ic.pdf", NOW - timedelta(hours=1),
                  case_name="PP v Someone 991231-99-0001")
        _topic(db, "demo", ic, "Area Two", "Sub Three")
        _doc(db, "demo", "waiting.pdf", NOW - timedelta(hours=1),
             status="inbox")
        # the other workspace must never leak in
        r = _doc(db, "real", "secret.pdf", NOW - timedelta(hours=1),
                 case_name="Private v Client")
        _topic(db, "real", r, "Private Area", "Private Sub")
        db.execute(
            "INSERT INTO events (workspace_id, kind, title, starts_at,"
            " location, status) VALUES"
            " ('demo','hearing','Hearing: Maju v Lee',?, 'High Court KL',"
            "  'confirmed'),"
            " ('demo','meeting','Proposed meeting',?, NULL, 'proposed'),"
            " ('demo','hearing','Long past',?, NULL, 'confirmed'),"
            " ('real','hearing','Real hearing',?, NULL, 'confirmed')",
            (_iso(NOW + timedelta(days=2, hours=6)),
             _iso(NOW + timedelta(days=1)),
             _iso(NOW - timedelta(days=5)),
             _iso(NOW + timedelta(days=1))))
    return store


def test_build_today_counts_and_scoping(seeded):
    with seeded.connect() as db:
        t = build_today(db, "demo", now=NOW)
    assert t["new_count"] == 5               # 3 + IC case + waiting file
    assert t["waiting_count"] == 1
    assert t["library_count"] == 5
    assert t["senders"] == ["Addin"]
    assert t["new_topics"][0]["name"] == "Sub Two"
    assert [e["title"] for e in t["upcoming"]] == ["Hearing: Maju v Lee"]
    assert t["proposed_events"] == 1
    names = [f["name"] for f in t["folders"]]
    # "Area One" rolled up into the Evidence law-area folder; the
    # unknown "Area Two" root became its own folder
    assert names == ["Evidence", "Area Two"]
    assert t["folders"][0]["count"] == 4
    # each folder card carries the root topic tag ids for its area
    assert t["folders"][0]["tag_ids"], "folder needs tag_ids to link"
    assert all(isinstance(i, int) for i in t["folders"][0]["tag_ids"])
    blob = repr(t)
    assert "Private" not in blob and "Real hearing" not in blob
    assert "991231" not in blob and "[IC]" in blob


def test_new_files_carry_doc_type(seeded):
    """The "New since" page folds files out under headings by doc_type,
    so every new_files item must carry it (UI refresh, 7 Dec)."""
    with seeded.connect() as db:
        t = build_today(db, "demo", now=NOW)
    assert len(t["new_files"]) == 5
    assert all("doc_type" in f for f in t["new_files"])
    # rows without a doc_type must surface as None, not be dropped
    assert t["new_files"][0]["doc_type"] is None


def test_since_defaults_to_last_digest(seeded):
    with seeded.connect(write=True) as db:
        db.execute("INSERT INTO digests (workspace_id, slot, at) VALUES"
                   " ('demo','morning',?)", (_iso(NOW - timedelta(minutes=90)),))
    with seeded.connect() as db:
        t = build_today(db, "demo", now=NOW)
    assert t["new_count"] == 2               # only the files of the last hour


def test_compose_reads_like_a_person(seeded):
    with seeded.connect() as db:
        t = build_today(db, "demo", now=NOW)
    text = compose(t, "morning", "https://anv.example/")
    assert text.startswith("**Good morning.**")
    assert "5 new files from Addin, about Sub Two" in text
    assert "Hearing: Maju v Lee, Wed 7 Jan, 2:30pm (High Court KL)" in text
    assert "1 date found in new files needs your OK before it goes" in text
    assert text.endswith("Open ANV: https://anv.example/")


def test_compose_quiet_day(store):
    with store.connect() as db:
        t = build_today(db, "demo", now=NOW)
    assert "No new files" in compose(t, "evening")


class _FakeSMTP:
    sent: list = []

    def __init__(self, host, port, timeout=None):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def starttls(self):
        pass

    def login(self, user, password):
        self.user = user

    def send_message(self, msg):
        _FakeSMTP.sent.append(msg)


def test_run_digest_sends_and_records(seeded, monkeypatch):
    posts = []

    def handler(request):
        posts.append(request)
        return httpx.Response(204)

    monkeypatch.setenv("DISCORD_WEBHOOK_URL_DEMO", "https://discord.test/hook")
    monkeypatch.setenv("SMTP_HOST", "smtp.test")
    monkeypatch.setenv("DIGEST_EMAIL_TO", "lawyer@example.test")
    monkeypatch.setenv("SMTP_USER", "anv@example.test")
    _FakeSMTP.sent = []
    r = run_digest(seeded, "demo", "lunch", now=NOW,
                   transport=httpx.MockTransport(handler),
                   smtp_factory=_FakeSMTP)
    assert r["discord"] is True and r["email"] is True
    assert len(posts) == 1 and b"Before lunch" in posts[0].content
    assert _FakeSMTP.sent[0]["To"] == "lawyer@example.test"
    assert "**" not in _FakeSMTP.sent[0].get_content()
    with seeded.connect() as db:
        row = db.execute("SELECT slot, sent_discord FROM digests").fetchone()
        audit = db.execute("SELECT action FROM audit").fetchone()
    assert (row["slot"], row["sent_discord"]) == ("lunch", 1)
    assert audit["action"] == "digest.send"


def test_failed_channel_does_not_stop_the_other(seeded, monkeypatch):
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://discord.test/hook")
    monkeypatch.setenv("SMTP_HOST", "smtp.test")
    monkeypatch.setenv("DIGEST_EMAIL_TO", "lawyer@example.test")

    def boom(request):
        raise httpx.ConnectError("down")

    _FakeSMTP.sent = []
    r = run_digest(seeded, "demo", None, now=NOW,
                   transport=httpx.MockTransport(boom),
                   smtp_factory=_FakeSMTP)
    assert r["discord"] is False and r["email"] is True


def test_no_channels_configured(seeded, monkeypatch):
    for k in ("DISCORD_WEBHOOK_URL", "DISCORD_WEBHOOK_URL_DEMO", "SMTP_HOST",
              "SMTP_HOST_DEMO", "DIGEST_EMAIL_TO"):
        monkeypatch.delenv(k, raising=False)
    r = run_digest(seeded, "demo", None, now=NOW)
    assert r["channels"] == []


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    import anv.digest
    monkeypatch.setattr(anv.digest, "_TRANSPORT",
                        httpx.MockTransport(lambda r: httpx.Response(204)))


def _client(store, handler=None):
    from anv.api import create_app
    return TestClient(create_app(store))


def test_routes_today_preview_send_and_rate_limit(seeded, monkeypatch):
    monkeypatch.setenv("DISCORD_WEBHOOK_URL_DEMO", "https://discord.test/h")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    c = _client(seeded, lambda r: httpx.Response(204))
    t = c.get("/api/demo/today").json()
    assert t["channels"] == ["discord"] and "folders" in t
    assert "Your ANV update" in c.get("/api/demo/digest/preview").json()["text"]
    assert c.get("/api/demo/digest/preview?slot=nope").status_code == 400
    first = c.post("/api/demo/digest/send")
    assert first.status_code == 200 and first.json()["discord"] is True
    assert c.post("/api/demo/digest/send").status_code == 429
    assert c.get("/api/nope/today").status_code == 404


def test_real_workspace_today_needs_a_session(seeded, monkeypatch):
    monkeypatch.setenv("OWNER_PASSWORD_HASH", "x")
    c = _client(seeded, lambda r: httpx.Response(204))
    assert c.get("/api/real/today").status_code == 401
    assert c.post("/api/real/digest/send").status_code == 401


def test_cron_needs_the_secret(seeded, monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "s3cret")
    monkeypatch.setenv("DISCORD_WEBHOOK_URL_DEMO", "https://discord.test/h")
    monkeypatch.delenv("DISCORD_WEBHOOK_URL", raising=False)
    monkeypatch.delenv("DISCORD_WEBHOOK_URL_REAL", raising=False)
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("SMTP_HOST_REAL", raising=False)
    c = _client(seeded, lambda r: httpx.Response(204))
    assert c.post("/cron/digest/morning").status_code == 404
    assert c.post("/cron/digest/morning",
                  headers={"X-Cron-Secret": "wrong"}).status_code == 404
    ok = c.post("/cron/digest/morning", headers={"X-Cron-Secret": "s3cret"})
    assert ok.status_code == 200
    assert ok.json() == {"slot": "morning", "sent": {"demo": ["discord"]}}
    assert c.post("/cron/digest/brunch",
                  headers={"X-Cron-Secret": "s3cret"}).status_code == 400


def test_cron_disabled_without_secret(seeded, monkeypatch):
    monkeypatch.delenv("CRON_SECRET", raising=False)
    c = _client(seeded, lambda r: httpx.Response(204))
    assert c.post("/cron/digest/morning",
                  headers={"X-Cron-Secret": ""}).status_code == 404
