"""App start, workspace guard, static shell (shared base)."""

from __future__ import annotations


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True}


def test_unknown_workspace_404(client):
    r = client.get("/api/evil/documents")
    assert r.status_code == 404
    assert r.json() == {"detail": "unknown workspace"}


def test_real_and_demo_workspaces_pass_guard(client):
    for ws in ("real", "demo"):
        r = client.get(f"/api/{ws}/documents")
        # no route yet in the skeleton, so FastAPI's own 404 — but never the
        # guard's "unknown workspace" body.
        assert r.json() != {"detail": "unknown workspace"}


def test_static_shell_served(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Oratrice" in r.text


def test_static_files_revalidate(client):
    """Claude clean-up: browsers must re-check the app's JS/CSS on every
    load (no-cache + ETag), or an iPhone keeps an old screen after a
    deploy. API responses are untouched."""
    for path in ("/", "/js/app.js", "/css/anv.css"):
        r = client.get(path)
        assert r.status_code == 200
        assert r.headers.get("cache-control") == "no-cache", path
