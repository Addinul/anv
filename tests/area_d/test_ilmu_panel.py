"""Area D 'Runs on ILMU' panel (§8.8, F12): the ai_calls log, read-only.

Every figure in the panel comes from ai_calls — these tests insert rows
directly and check the endpoint returns exactly them, per-workspace.
"""

from __future__ import annotations

from fastapi.testclient import TestClient


def _row(db, workspace, model, feature="read", est_rm=0.01,
         prompt=100, completion=50, ok=1):
    db.execute(
        "INSERT INTO ai_calls (workspace_id, feature, model, prompt_tokens,"
        " cached_tokens, completion_tokens, est_rm, billing, latency_ms, ok)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        (workspace, feature, model, prompt, 0, completion, est_rm,
         "plan", 500, ok))


def test_ai_calls_scoped_and_totalled(client, store):
    """2 demo rows across 2 models + 1 real row: only demo rows return,
    with per-model totals and overall est_rm."""
    with store.connect(write=True) as db:
        _row(db, "demo", "ilmu-glow", est_rm=0.01)
        _row(db, "demo", "ilmu-glow", feature="search", est_rm=0.02)
        _row(db, "demo", "ilmu-voice", est_rm=0.03)
        _row(db, "real", "ilmu-glow", est_rm=9.99)
    r = client.get("/api/demo/ai-calls")
    assert r.status_code == 200
    body = r.json()
    assert len(body["calls"]) == 3
    assert all(c["model"] != "real-only" for c in body["calls"])
    # per-model totals, calls desc
    totals = body["totals"]
    assert [t["model"] for t in totals][:1] == ["ilmu-glow"]
    glow = [t for t in totals if t["model"] == "ilmu-glow"][0]
    assert glow["calls"] == 2
    assert glow["prompt_tokens"] == 200
    assert glow["completion_tokens"] == 100
    assert glow["est_rm"] == 0.03
    voice = [t for t in totals if t["model"] == "ilmu-voice"][0]
    assert voice["calls"] == 1 and voice["est_rm"] == 0.03
    # overall
    assert body["overall"]["calls"] == 3
    assert body["overall"]["est_rm"] == 0.06
    # the real workspace's row never leaks into demo
    assert all(c["est_rm"] != 9.99 for c in body["calls"])


def test_ai_calls_newest_first_limited_to_50(client, store):
    with store.connect(write=True) as db:
        for i in range(55):
            _row(db, "demo", "ilmu-glow", feature=f"f{i}")
    r = client.get("/api/demo/ai-calls")
    body = r.json()
    assert len(body["calls"]) == 50
    # newest inserted row is at (unique feature names, id DESC tiebreak)
    features = [c["feature"] for c in body["calls"]]
    assert features == [f"f{i}" for i in range(54, 4, -1)]


def test_ai_calls_unknown_workspace_404(client):
    assert client.get("/api/nope/ai-calls").status_code == 404


def test_ai_calls_host_region_from_env(client, store, monkeypatch):
    monkeypatch.setenv("ANV_HOST_REGION", "Malaysia West")
    assert client.get("/api/demo/ai-calls").json()["host_region"] \
        == "Malaysia West"
    monkeypatch.delenv("ANV_HOST_REGION", raising=False)
    assert client.get("/api/demo/ai-calls").json()["host_region"] is None


def test_ai_calls_empty_workspace(client):
    r = client.get("/api/demo/ai-calls")
    assert r.status_code == 200
    body = r.json()
    assert body["calls"] == [] and body["totals"] == []
    assert body["overall"]["calls"] == 0
    assert body["overall"]["est_rm"] is None
