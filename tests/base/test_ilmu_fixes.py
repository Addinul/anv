"""Review fixes 2–4: rerank endpoint, make_client, caps and AIUnavailable."""

from __future__ import annotations

import pytest

from anv.ilmu import (
    AIRateLimited,
    AIUnavailable,
    BASE_URL,
    NO_CAPTURE_HEADER,
    IlmuWrapper,
    make_client,
)


# -- fix 2/5: rerank endpoint, ILMU response shape ---------------------------


def test_rerank_posts_to_rerank_endpoint(store, fake_client, rerank_server):
    wrapper = IlmuWrapper(fake_client, store, "real")
    result = wrapper.rerank("search", "bge-reranker",
                            query="service of writ",
                            documents=["para one", "para two"], top_n=10)
    # ILMU docs: results[].index and results[].relevance_score (probe fix 5)
    assert result["results"][0] == {"index": 1, "relevance_score": 0.9}
    call = rerank_server["calls"][0]
    assert call["url"] == f"{BASE_URL}/rerank"
    assert call["json"] == {
        "model": "bge-reranker", "query": "service of writ",
        "documents": ["para one", "para two"], "top_n": 10,
    }
    with store.connect() as db:
        row = db.execute("SELECT model, ok FROM ai_calls").fetchone()
    assert tuple(row) == ("bge-reranker", 1)


def test_rerank_402_maps_to_credit_unavailable(store, fake_client, rerank_server):
    rerank_server["status"] = 402
    wrapper = IlmuWrapper(fake_client, store, "demo")
    with pytest.raises(AIUnavailable) as exc:
        wrapper.rerank("search", "bge-reranker", query="q", documents=["d"])
    assert exc.value.reason == "credit"
    # the failed call is still logged (ok=0), never a raw error upstream
    with store.connect() as db:
        ok = db.execute("SELECT ok FROM ai_calls").fetchone()
    assert tuple(ok) == (0,)


def test_rerank_429_without_billing_code_is_rate_limit(
        store, fake_client, rerank_server):
    """Probe fix 3: a bare 429 (no x-ilmu-error-code) is a rate limit —
    retried with backoff, and when it persists it raises AIRateLimited,
    NOT AIUnavailable('quota') — the UI must not say 'paused for today'."""
    from anv.ilmu import AIRateLimited

    rerank_server["status"] = 429
    wrapper = IlmuWrapper(fake_client, store, "demo")
    with pytest.raises(AIRateLimited):
        wrapper.rerank("search", "bge-reranker", query="q", documents=["d"])


def test_rerank_billing_error_codes(store, fake_client, rerank_server):
    """x-ilmu-error-code decides: billing.no_allocation → credit,
    billing.token_quota_exhausted → quota (probe fix 3, ILMU docs)."""
    import httpx

    class FakeResponse:
        def __init__(self, code, status):
            self.status_code = status
            self.text = "err"
            self.headers = {"x-ilmu-error-code": code}

        def raise_for_status(self):
            if self.status_code >= 400:
                raise httpx.HTTPStatusError("err", request=None, response=self)

    def make_post(code, status):
        def fake_post(url, json=None, headers=None, timeout=None):
            return FakeResponse(code, status)
        return fake_post

    wrapper = IlmuWrapper(fake_client, store, "real")
    orig = httpx.post
    try:
        httpx.post = make_post("billing.no_allocation", 402)
        with pytest.raises(AIUnavailable) as exc:
            wrapper.rerank("search", "bge-reranker", query="q", documents=["d"])
        assert exc.value.reason == "credit"

        httpx.post = make_post("billing.token_quota_exhausted", 429)
        with pytest.raises(AIUnavailable) as exc:
            wrapper.rerank("search", "bge-reranker", query="q", documents=["d"])
        assert exc.value.reason == "quota"

        # code wins over status: 402 status + quota code → quota
        httpx.post = make_post("billing.token_quota_exhausted", 402)
        with pytest.raises(AIUnavailable) as exc:
            wrapper.rerank("search", "bge-reranker", query="q", documents=["d"])
        assert exc.value.reason == "quota"
    finally:
        httpx.post = orig


def test_rerank_rate_limit_retries_then_succeeds(store, fake_client, rerank_server):
    """Probe fix 3: a transient bare 429 is retried and the call succeeds."""
    import httpx

    attempts = {"n": 0}

    class FakeResponse:
        status_code = 200
        text = ""
        headers = {}

        def json(self):
            return {"results": [{"index": 0, "relevance_score": 0.7}]}

    class RateLimitedResponse:
        status_code = 429
        text = "slow down"
        headers = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        attempts["n"] += 1
        if attempts["n"] == 1:
            return RateLimitedResponse()
        return FakeResponse()

    orig = httpx.post
    httpx.post = fake_post
    try:
        wrapper = IlmuWrapper(fake_client, store, "real")
        result = wrapper.rerank("search", "bge-reranker", query="q",
                                documents=["d"])
        assert result["results"][0]["relevance_score"] == 0.7
        assert attempts["n"] == 2          # one retry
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


# -- fix 4 + probe 2/7: daily RM caps on every method, MYT day boundary ----


def _spend(store, workspace_id, rm, at=None):
    with store.connect() as db:
        store.log_ai_call(db, workspace_id, "reader", "ilmu-mini-v3.3", "payg",
                          est_rm=rm, ok=True)
        if at is not None:
            db.execute("UPDATE ai_calls SET at = ? WHERE id ="
                       " (SELECT MAX(id) FROM ai_calls)", (at,))


def test_payg_cap_blocks_call(store, fake_client, monkeypatch):
    monkeypatch.setenv("ANV_DEMO_DAILY_CAP_RM", "1.0")
    _spend(store, "demo", 1.0)   # demo workspace already at cap
    wrapper = IlmuWrapper(fake_client, store, "demo")
    with pytest.raises(AIUnavailable) as exc:
        wrapper.chat("reader", "ilmu-mini-v3.3", messages=[])
    assert exc.value.reason == "cap"


def test_cap_blocks_every_method(store, fake_client, monkeypatch, tmp_path):
    """Probe fix 2: embed, rerank, transcribe and speak are capped too."""
    monkeypatch.setenv("ANV_REAL_DAILY_CAP_RM", "0.0")
    wrapper = IlmuWrapper(fake_client, store, "real")
    audio = tmp_path / "n.webm"
    audio.write_bytes(b"...")
    for attempt in (
        lambda: wrapper.embed("index", "ilmu-embedding-v1", inputs=["x"]),
        lambda: wrapper.rerank("search", "bge-reranker", query="q",
                               documents=["d"]),
        lambda: wrapper.transcribe("voice", "ilmu-asr-v4.2",
                                   audio_path=audio, audio_seconds=1.0),
        lambda: wrapper.speak("digest", "ilmu-tts-v2.1", text="x"),
    ):
        with pytest.raises(AIUnavailable) as exc:
            attempt()
        assert exc.value.reason == "cap"


def test_cap_day_boundary_is_midnight_myt(store, fake_client, monkeypatch):
    """Probe fix 7: spend from before midnight MYT (16:00 UTC yesterday)
    doesn't count against today's cap."""
    monkeypatch.setenv("ANV_REAL_DAILY_CAP_RM", "1.0")
    from zoneinfo import ZoneInfo
    import datetime as dt

    myt = ZoneInfo("Asia/Kuala_Lumpur")
    now_my = dt.datetime.now(myt)
    # 09:00 MYT today in UTC terms = 01:00 UTC today
    today_utc = now_my.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    yesterday_utc = (
        now_my - dt.timedelta(days=1)
    ).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")

    _spend(store, "real", 5.0, at=yesterday_utc)   # yesterday: doesn't count
    _spend(store, "real", 0.5, at=today_utc)       # today: counts

    wrapper = IlmuWrapper(fake_client, store, "real")
    wrapper.chat("reader", "ilmu-mini-v3.3", messages=[])   # 0.5 < 1.0: allowed

    _spend(store, "real", 0.6, at=today_utc)       # today total 1.1 ≥ 1.0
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
