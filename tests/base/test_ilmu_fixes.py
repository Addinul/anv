"""Review fixes 2–4: rerank endpoint, make_client, caps and AIUnavailable."""

from __future__ import annotations

import pytest

from anv.ilmu import (
    AIUnavailable,
    BASE_URL,
    NO_CAPTURE_HEADER,
    IlmuWrapper,
    make_client,
)


# -- fix 2: rerank via POST /v1/rerank ----------------------------------------


def test_rerank_posts_to_rerank_endpoint(store, fake_client, rerank_server):
    wrapper = IlmuWrapper(fake_client, store, "real")
    result = wrapper.rerank("search", "bge-reranker",
                            query="service of writ",
                            documents=["para one", "para two"], top_n=10)
    assert result["results"][0] == {"index": 1, "score": 0.9}
    call = rerank_server["calls"][0]
    assert call["url"] == f"{BASE_URL}/rerank"
    assert call["json"] == {
        "model": "bge-reranker", "query": "service of writ",
        "documents": ["para one", "para two"], "top_n": 10,
    }
    with store.connect() as db:
        model, ok = db.execute("SELECT model, ok FROM ai_calls").fetchone()
    assert (model, ok) == ("bge-reranker", 1)


def test_rerank_402_maps_to_credit_unavailable(store, fake_client, rerank_server):
    rerank_server["status"] = 402
    wrapper = IlmuWrapper(fake_client, store, "demo")
    with pytest.raises(AIUnavailable) as exc:
        wrapper.rerank("search", "bge-reranker", query="q", documents=["d"])
    assert exc.value.reason == "credit"
    # the failed call is still logged (ok=0), never a raw error upstream
    with store.connect() as db:
        ok = db.execute("SELECT ok FROM ai_calls").fetchone()[0]
    assert ok == 0


def test_rerank_429_maps_to_quota_unavailable(store, fake_client, rerank_server):
    rerank_server["status"] = 429
    wrapper = IlmuWrapper(fake_client, store, "demo")
    with pytest.raises(AIUnavailable) as exc:
        wrapper.rerank("search", "bge-reranker", query="q", documents=["d"])
    assert exc.value.reason == "quota"


def test_rerank_x_ilmu_error_code_header(store, fake_client, rerank_server):
    import httpx

    class FakeResponse:
        status_code = 400
        text = "err"
        headers = {"x-ilmu-error-code": "insufficient_credit"}

        def raise_for_status(self):
            raise httpx.HTTPStatusError("err", request=None, response=self)

    import anv.ilmu as ilmu_mod

    def fake_post(url, json=None, headers=None, timeout=None):
        return FakeResponse()

    orig = httpx.post
    httpx.post = fake_post
    try:
        wrapper = IlmuWrapper(fake_client, store, "real")
        with pytest.raises(AIUnavailable) as exc:
            wrapper.rerank("search", "bge-reranker", query="q", documents=["d"])
        assert exc.value.reason == "credit"   # from the header, not the status
    finally:
        httpx.post = orig


# -- fix 3: make_client --------------------------------------------------------


def test_make_client_config():
    client = make_client(api_key="test-key")
    assert str(client.base_url) == BASE_URL + "/"
    assert client.api_key == "test-key"
    assert client.default_headers.get("X-ILMU-No-Capture") == "true"
    assert client.timeout == 120.0
    assert client.max_retries == 2


def test_make_client_reads_env(monkeypatch):
    monkeypatch.setenv("ILMU_API_KEY", "env-key")
    client = make_client()
    assert client.api_key == "env-key"


def test_make_client_no_capture_default_header():
    client = make_client(api_key="k")
    assert client.default_headers.get("X-ILMU-No-Capture") == "true"


# -- fix 4: daily RM caps before PAYG calls ------------------------------------


def _spend(store, workspace_id, rm):
    with store.connect() as db:
        store.log_ai_call(db, workspace_id, "reader", "ilmu-mini-v3.3", "payg",
                          est_rm=rm, ok=True)


def test_payg_cap_blocks_call(store, fake_client, monkeypatch):
    monkeypatch.setenv("ANV_DEMO_DAILY_CAP_RM", "1.0")
    _spend(store, "demo", 1.0)   # demo workspace already at cap
    wrapper = IlmuWrapper(fake_client, store, "demo")
    with pytest.raises(AIUnavailable) as exc:
        wrapper.chat("reader", "ilmu-mini-v3.3", messages=[])
    assert exc.value.reason == "cap"


def test_payg_cap_allows_below_limit(store, fake_client, monkeypatch):
    monkeypatch.setenv("ANV_REAL_DAILY_CAP_RM", "2.0")
    wrapper = IlmuWrapper(fake_client, store, "real")
    wrapper.chat("reader", "ilmu-mini-v3.3", messages=[])   # not blocked
    with store.connect() as db:
        count = db.execute(
            "SELECT COUNT(*) FROM ai_calls WHERE feature = 'reader'"
        ).fetchone()[0]
    assert count == 1


def test_plan_models_never_capped(store, fake_client, monkeypatch):
    monkeypatch.setenv("ANV_DEMO_DAILY_CAP_RM", "0.0")
    wrapper = IlmuWrapper(fake_client, store, "demo")
    # plan-billed: cap is 0 but the call goes through
    wrapper.chat("quick-question", "ilmu-glm-5.3-flash", messages=[])
    wrapper.chat("brief", "ilmu-glm-5.3", messages=[])


def test_sdk_402_429_mapped(store, fake_client):
    class FakeStatusError(Exception):
        status_code = 402

    fake_client.fail_with = FakeStatusError("no credit")

    class _FailChat:
        def create(self, **kwargs):
            raise fake_client.fail_with

    fake_client.chat = SimpleNamespace(completions=_FailChat()) if False else None
    # simpler: patch the completions object directly
    from types import SimpleNamespace as NS

    class _Completions:
        def create(self, **kwargs):
            raise FakeStatusError("no credit")

    fake_client.chat = NS(completions=_Completions())
    wrapper = IlmuWrapper(fake_client, store, "real")
    with pytest.raises(AIUnavailable) as exc:
        wrapper.chat("reader", "ilmu-mini-v3.3", messages=[])
    assert exc.value.reason == "credit"


# -- fix 10: ilmu-glm-5.3 is plan-billed until the quota check -----------------


def test_glm_53_plan_billed(store, fake_client):
    wrapper = IlmuWrapper(fake_client, store, "real")
    wrapper.chat("brief", "ilmu-glm-5.3", messages=[])
    with store.connect() as db:
        billing = db.execute("SELECT billing FROM ai_calls").fetchone()[0]
    assert billing == "plan"
