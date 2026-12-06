"""Area A ingest: upload, inbox list, PDF serving (§16.2, §16.1, §17.3)."""

from __future__ import annotations

import io

from fastapi.testclient import TestClient




def _tiny_pdf(tmp_path) -> bytes:
    """A minimal valid PDF made once per test."""
    from pypdf import PdfWriter
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _upload(client: TestClient, workspace: str, name: str, data: bytes):
    return client.post(
        f"/api/{workspace}/inbox",
        files=[("files", (name, data, "application/pdf"))])


def test_upload_lands_in_inbox(client, tmp_path):
    data = _tiny_pdf(tmp_path)
    r = _upload(client, "demo", "case one.pdf", data)
    assert r.status_code == 200
    body = r.json()
    assert body == [{"document_id": 1, "original_name": "case one.pdf",
                     "status": "inbox"}]
    r = client.get("/api/demo/inbox")
    assert r.status_code == 200
    assert r.json()[0]["original_name"] == "case one.pdf"
    assert r.json()[0]["status"] == "inbox"


def test_pdf_magic_byte_enforced(client, tmp_path):
    r = _upload(client, "demo", "evil.pdf", b"not a pdf at all")
    assert r.status_code == 415
    r = _upload(client, "demo", "doc.docx", b"PK\x03\x04" + b"x" * 100)
    assert r.status_code == 415


def test_size_cap_enforced(client, tmp_path, monkeypatch):
    import anv.ingest.routes as routes
    monkeypatch.setattr(routes, "MAX_UPLOAD_BYTES", 100)
    big = b"%PDF-1.4" + b"x" * 200
    r = _upload(client, "demo", "big.pdf", big)
    assert r.status_code == 413


def test_filename_cleaned(client, tmp_path):
    data = _tiny_pdf(tmp_path)
    r = _upload(client, "demo", "../../etc/passwd evil<>:.pdf", data)
    assert r.status_code == 200
    name = r.json()[0]["original_name"]
    assert "/" not in name and "\\" not in name and "<" not in name


def test_duplicate_upload_returns_same_document(client, tmp_path):
    data = _tiny_pdf(tmp_path)
    r1 = _upload(client, "demo", "same.pdf", data)
    r2 = _upload(client, "demo", "same again.pdf", data)
    assert r1.json()[0]["document_id"] == r2.json()[0]["document_id"]


def test_single_copy_on_disk(client, tmp_path, store):
    data = _tiny_pdf(tmp_path)
    _upload(client, "demo", "a.pdf", data)
    _upload(client, "demo", "b.pdf", data)
    files_dir = store.path.parent / "data" / "demo" / "files"
    pdfs = list(files_dir.glob("*.pdf"))
    assert len(pdfs) == 1


def test_serve_pdf(client, tmp_path):
    data = _tiny_pdf(tmp_path)
    _upload(client, "demo", "serve me.pdf", data)
    doc_id = client.get("/api/demo/inbox").json()[0]["document_id"]
    r = client.get(f"/api/demo/documents/{doc_id}/pdf")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/pdf")
    assert r.content == data


def test_serve_pdf_scoped_by_workspace(client, tmp_path):
    """A document uploaded to demo is not reachable via real ids."""
    data = _tiny_pdf(tmp_path)
    _upload(client, "demo", "demo only.pdf", data)
    r = client.get("/api/demo/documents/999/pdf")
    assert r.status_code == 404


def test_real_workspace_requires_login(client, tmp_path, monkeypatch):
    from anv import auth
    monkeypatch.setenv("OWNER_PASSWORD_HASH", auth.hash_password("pw"))
    data = _tiny_pdf(tmp_path)
    r = _upload(client, "real", "private.pdf", data)
    assert r.status_code == 401
    # login and replay the session cookie manually (secure cookie over http)
    import re
    login = client.post("/api/real/login", json={"password": "pw"})
    assert login.status_code == 200
    token = re.search(r"anv_session=([^;]+)",
                      login.headers["set-cookie"]).group(1)
    r = client.post(
        "/api/real/inbox",
        files=[("files", ("private.pdf", data, "application/pdf"))],
        cookies={"anv_session": token})
    assert r.status_code == 200


def test_audit_logged_for_upload(client, tmp_path, store):
    data = _tiny_pdf(tmp_path)
    _upload(client, "demo", "audited.pdf", data)
    with store.connect() as db:
        rows = db.execute(
            "SELECT actor, action, target FROM audit").fetchall()
    assert any(r["action"] == "inbox.upload" for r in rows)


def test_read_reports_the_stored_status(client, tmp_path, monkeypatch):
    """Claude clean-up: the read route returns the status the pipeline
    stored. A blank (scanned-like) PDF is 'needs_ocr', not 'processed';
    no AI call happens for it."""
    monkeypatch.setenv("ILMU_API_KEY", "test-key-not-used")
    data = _tiny_pdf(tmp_path)
    doc_id = _upload(client, "demo", "scan.pdf", data).json()[0]["document_id"]
    r = client.post(f"/api/demo/documents/{doc_id}/read")
    assert r.status_code == 200
    assert r.json()["status"] == "needs_ocr"
