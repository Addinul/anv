"""Single wrapper for every ILMU API call.

Rules (spec §7.3, §8.8, §13.3, §13.4):
- one API key, base URL https://api.ilmu.ai/v1, via the openai SDK;
- every request sends header X-ILMU-No-Capture: true;
- every call is logged to ai_calls (tokens from the usage object, est_rm from
  the rates table, billing plan/payg, latency, ok, no_capture);
- model IDs and rates are exact as written on ILMU's pricing page (5 Dec 2026).

Areas must build clients with make_client() (never the raw SDK) and go through
IlmuWrapper for every call. Tests pass a fake client that replays recorded
responses (spec §7.1).
"""

from __future__ import annotations

import datetime
import os
from dataclasses import dataclass
from typing import Any

BASE_URL = "https://api.ilmu.ai/v1"
API_TIMEOUT_SECONDS = 120.0
API_MAX_RETRIES = 2


def make_client(api_key: str | None = None):
    """The only way areas construct an ILMU client.

    OpenAI SDK, base_url https://api.ilmu.ai/v1, ILMU_API_KEY from env,
    default no-capture header, timeout and retries. Raises AIUnavailable
    when no key is configured (callers show the friendly message, never
    a raw SDK error — §8.10).
    """
    from openai import OpenAI

    key = api_key if api_key is not None else os.environ.get("ILMU_API_KEY", "")
    if not key:
        raise AIUnavailable("credit",
                            "ILMU_API_KEY is not configured on this"
                            " deployment")
    return OpenAI(
        api_key=key,
        base_url=BASE_URL,
        default_headers=NO_CAPTURE_HEADER,
        timeout=API_TIMEOUT_SECONDS,
        max_retries=API_MAX_RETRIES,
    )

# RM per 1M tokens unless noted (ILMU pricing page, 5 Dec 2026 — spec §13.4).
RATES: dict[str, dict[str, float]] = {
    "ilmu-glm-5.3": {"input": 5.15, "cached": 0.95, "output": 16.05},
    "ilmu-glm-5.3-flash": {"input": 0.55, "cached": 0.10, "output": 1.85},
    "ilmu-mini-v3.3": {"input": 0.20, "cached": 0.02, "output": 1.20},
    "ilmu-vision-v1.3": {"input": 1.60, "cached": 0.16, "output": 4.80},
    "ilmu-v3.1": {"input": 4.00, "cached": 0.40, "output": 16.00},
    "ilmu-embedding-v1": {"per_1m_input": 0.40},
    "bge-m3": {"per_1m_input": 0.04},
    "bge-reranker": {"per_1m_input": 0.04},
    "ilmu-asr-v4.2": {"per_audio_second": 0.0002},
    "ilmu-tts-v2.1": {"per_1k_chars": 0.08},
}

NO_CAPTURE_HEADER = {"X-ILMU-No-Capture": "true"}

# Models billed to plan quota instead of PAYG. ilmu-glm-5.3 is treated as
# plan-billed until the day-1 quota check says otherwise (review fix 10).
PLAN_MODELS = {"ilmu-glm-5.3-flash", "ilmu-glm-5.3"}

# Spec §8.10: on cap/402/429 the UI shows this, never a raw error.
FRIENDLY_PAUSED_MESSAGE = (
    "Live AI is paused for the demo today. The examples above still work."
)


class AIUnavailable(Exception):
    """402/429 with a billing cause, or the daily RM cap tripped.

    Reasons: "credit" (billing.no_allocation / 402), "quota"
    (billing.token_quota_exhausted), "cap" (daily RM cap). Callers map this
    to the friendly §8.10 message, never a raw error.
    """

    def __init__(self, reason: str, detail: str = ""):
        self.reason = reason
        self.detail = detail
        super().__init__(f"AI unavailable ({reason}): {detail}")


class AIRateLimited(Exception):
    """A bare 429 with no billing error code: a rate limit, not a pause.

    The wrapper retries these with backoff; if retries exhaust, the caller
    may retry later — it must NOT show 'live AI is paused for today'.
    """


# x-ilmu-error-code (ILMU docs) → AIUnavailable reason.
_ERROR_CODE_REASONS = {
    "billing.no_allocation": "credit",
    "billing.token_quota_exhausted": "quota",
}


@dataclass
class CallRecord:
    feature: str
    model: str
    billing: str
    prompt_tokens: int | None
    cached_tokens: int | None
    completion_tokens: int | None
    audio_seconds: float | None
    chars: int | None
    est_rm: float
    latency_ms: int
    ok: bool


def estimate_rm(model: str, *, prompt_tokens=0, cached_tokens=0,
                completion_tokens=0, audio_seconds=0.0, chars=0) -> float:
    """PAYG-equivalent cost in RM; plan-billed calls log it labelled as such."""
    rate = RATES[model]
    rm = 0.0
    if "input" in rate:
        charged_input = max(prompt_tokens - cached_tokens, 0)
        rm += charged_input * rate["input"] / 1_000_000
        rm += cached_tokens * rate["cached"] / 1_000_000
        rm += completion_tokens * rate["output"] / 1_000_000
    if "per_1m_input" in rate:
        rm += prompt_tokens * rate["per_1m_input"] / 1_000_000
    if "per_audio_second" in rate:
        rm += audio_seconds * rate["per_audio_second"]
    if "per_1k_chars" in rate:
        rm += chars * rate["per_1k_chars"] / 1000
    return round(rm, 6)


class IlmuWrapper:
    """Every AI feature calls through one of these methods, never the SDK."""

    def __init__(self, client, store, workspace_id: str, *,
                 base_url: str = BASE_URL,
                 api_key: str | None = None,
                 timeout: float = API_TIMEOUT_SECONDS):
        self.client = client          # openai-compatible (real or fake)
        self.store = store
        self.workspace_id = workspace_id
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._api_key = api_key if api_key is not None else \
            os.environ.get("ILMU_API_KEY", "")

    def _headers(self) -> dict[str, str]:
        headers = dict(NO_CAPTURE_HEADER)
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    @staticmethod
    def _raise_unavailable(response) -> None:
        """Map an ILMU error response (probe fix 3).

        Priority: the x-ilmu-error-code header (ILMU docs) decides; without
        it, 402 → credit and 429 → a bare rate limit (AIRateLimited — retry,
        never 'paused for today').
        """
        code = response.headers.get("x-ilmu-error-code", "")
        snippet = str(response.text)[:200]
        reason = _ERROR_CODE_REASONS.get(code)
        if reason:
            raise AIUnavailable(reason, f"{code}: {snippet}")
        if response.status_code == 402:
            raise AIUnavailable("credit", snippet)
        if response.status_code == 429:
            raise AIRateLimited(snippet)
        response.raise_for_status()

    def _call_with_retry(self, feature: str, model: str, do_call, *,
                         backoff_base: float = 0.5):
        """Run an AI call, retrying bare 429 rate limits with backoff.

        Billing 402/429s (AIUnavailable) are not retried — they mean the
        day is over for that workspace. Retries are capped at
        API_MAX_RETRIES.
        """
        import time
        attempts = 1 + max(0, API_MAX_RETRIES)
        for attempt in range(attempts):
            try:
                return do_call()
            except AIRateLimited:
                if attempt == attempts - 1:
                    raise
                time.sleep(backoff_base * (2 ** attempt))
        raise AIRateLimited("unreachable")

    # -- logging ------------------------------------------------------------

    def _guard_no_open_write(self) -> None:
        """Enforce the rule: no AI call while a store write transaction is
        open (probe fix 1). The old park-and-flush fallback is gone — the
        correct reader flow is write → commit → AI call → write.
        """
        if self.store.in_writing_transaction():
            raise RuntimeError(
                "AI call attempted while a store write transaction is open."
                " Commit (or roll back) before calling ILMU, then write the"
                " results in a new transaction."
            )

    def _log(self, record: CallRecord) -> None:
        self._log_now(record)

    def _log_now(self, record: CallRecord) -> None:
        with self.store.connect(write=True) as db:
            self.store.log_ai_call(
                db, self.workspace_id, record.feature, record.model,
                record.billing,
                prompt_tokens=record.prompt_tokens,
                cached_tokens=record.cached_tokens,
                completion_tokens=record.completion_tokens,
                audio_seconds=record.audio_seconds,
                chars=record.chars,
                est_rm=record.est_rm,
                latency_ms=record.latency_ms,
                ok=record.ok,
            )

    def _billing(self, model: str) -> str:
        return "plan" if model in PLAN_MODELS else "payg"

    def _check_cap(self, model: str) -> None:
        """Review fix 4 + probe fix 2/7: enforce the daily RM cap before every
        PAYG call, on the Asia/Kuala_Lumpur day boundary.

        Sums successful PAYG est_rm for this workspace since midnight MYT
        and raises AIUnavailable('cap') at the limit. Plan-billed models are
        never capped.
        """
        if model in PLAN_MODELS:
            return
        from anv import config
        from zoneinfo import ZoneInfo

        myt = ZoneInfo("Asia/Kuala_Lumpur")
        today = datetime.datetime.now(myt).strftime("%Y-%m-%d")
        # ai_calls.at is UTC ISO-8601; midnight MYT is 16:00 UTC of the
        # previous day (MYT is UTC+8, no DST).
        boundary_utc = (
            datetime.datetime.strptime(today, "%Y-%m-%d")
            .replace(hour=16, tzinfo=datetime.timezone.utc)
            - datetime.timedelta(days=1)
        ).strftime("%Y-%m-%dT%H:%M:%S")
        cap = (config.demo_daily_cap_rm() if self.workspace_id == "demo"
               else config.real_daily_cap_rm())
        with self.store.connect() as db:
            spent = db.execute(
                "SELECT COALESCE(SUM(est_rm), 0) FROM ai_calls"
                " WHERE workspace_id = ? AND billing = 'payg' AND ok = 1"
                " AND at >= ?",
                (self.workspace_id, boundary_utc),
            ).fetchone()[0]
        if spent >= cap:
            raise AIUnavailable(
                "cap",
                f"workspace {self.workspace_id} spent RM{spent:.2f} since"
                f" midnight MYT, cap RM{cap:.2f}",
            )

    @staticmethod
    def _map_sdk_unavailable(exc: Exception) -> None:
        """SDK exceptions carry status_code (+ possibly response headers);
        map billing 402/429 to AIUnavailable and bare 429 to AIRateLimited
        (probe fix 3)."""
        status = getattr(exc, "status_code", None) or getattr(
            getattr(exc, "response", None), "status_code", None)
        if status is None:
            return
        response = getattr(exc, "response", None)
        code = ""
        if response is not None:
            headers = getattr(response, "headers", {}) or {}
            code = headers.get("x-ilmu-error-code", "")
        reason = _ERROR_CODE_REASONS.get(code)
        if reason:
            raise AIUnavailable(reason, f"{code}: {str(exc)[:200]}") from exc
        if status == 402:
            raise AIUnavailable("credit", str(exc)[:200]) from exc
        if status == 429:
            raise AIRateLimited(str(exc)[:200]) from exc

    # -- chat ---------------------------------------------------------------

    def chat(self, feature: str, model: str, *, messages, **params) -> Any:
        """One chat completion. Returns the response object; logs the call.
        Bare 429 rate limits retry with backoff; billing 402/429 raise
        AIUnavailable."""
        import time
        self._guard_no_open_write()
        self._check_cap(model)
        started = time.perf_counter()
        ok = True
        response = None

        def do_call():
            return self.client.chat.completions.create(
                model=model, messages=messages,
                extra_headers=NO_CAPTURE_HEADER, **params,
            )

        try:
            response = self._call_with_retry(feature, model, do_call)
            return response
        except Exception as exc:
            ok = False
            self._map_sdk_unavailable(exc)
            raise
        finally:
            latency_ms = int((time.perf_counter() - started) * 1000)
            usage = getattr(response, "usage", None) if response is not None else None
            prompt = getattr(usage, "prompt_tokens", 0) or 0
            details = getattr(usage, "prompt_tokens_details", None)
            cached = getattr(details, "cached_tokens", 0) or 0
            completion = getattr(usage, "completion_tokens", 0) or 0
            self._log(CallRecord(
                feature=feature, model=model, billing=self._billing(model),
                prompt_tokens=prompt, cached_tokens=cached,
                completion_tokens=completion, audio_seconds=None, chars=None,
                est_rm=estimate_rm(model, prompt_tokens=prompt,
                                   cached_tokens=cached,
                                   completion_tokens=completion),
                latency_ms=latency_ms, ok=ok,
            ))

    # -- embeddings / rerank --------------------------------------------------

    def embed(self, feature: str, model: str, *, inputs) -> Any:
        import time
        self._guard_no_open_write()
        self._check_cap(model)
        started = time.perf_counter()
        ok = True
        response = None

        def do_call():
            return self.client.embeddings.create(
                model=model, input=inputs,
                extra_headers=NO_CAPTURE_HEADER,
            )

        try:
            response = self._call_with_retry(feature, model, do_call)
            return response
        except Exception as exc:
            ok = False
            self._map_sdk_unavailable(exc)
            raise
        finally:
            latency_ms = int((time.perf_counter() - started) * 1000)
            data = getattr(response, "data", []) if response is not None else []
            # Embedding endpoints bill by input size; approximate tokens from
            # the input strings when usage is missing.
            usage = getattr(response, "usage", None) if response is not None else None
            tokens = getattr(usage, "total_tokens", 0) or 0
            if not tokens:
                tokens = sum(len(str(i)) for i in inputs) // 4
            self._log(CallRecord(
                feature=feature, model=model, billing=self._billing(model),
                prompt_tokens=tokens, cached_tokens=None, completion_tokens=None,
                audio_seconds=None, chars=None,
                est_rm=estimate_rm(model, prompt_tokens=tokens),
                latency_ms=latency_ms, ok=ok,
            ))

    def rerank(self, feature: str, model: str, *, query, documents, top_n=10) -> Any:
        """bge-reranker: POST https://api.ilmu.ai/v1/rerank (model, query,
        documents, top_n) with the no-capture header. Not part of the openai
        SDK surface, so this uses httpx directly. Bare 429s retry with
        backoff; billing 402/429 raise AIUnavailable.
        Returns the parsed JSON body:
        {"results": [{"index": i, "relevance_score": s}, ...]} per ILMU docs.
        """
        import json as _json
        import time
        import httpx

        self._guard_no_open_write()
        self._check_cap(model)
        url = f"{self.base_url}/rerank"
        payload = {"model": model, "query": query, "documents": documents,
                   "top_n": top_n}
        started = time.perf_counter()
        ok = True
        status = None
        body_text = None
        response = None

        def do_call():
            response = httpx.post(
                url, json=payload,
                headers=self._headers(), timeout=self.timeout,
            )
            status = response.status_code
            if status >= 400 or response.headers.get("x-ilmu-error-code"):
                self._raise_unavailable(response)
            return response.json()

        try:
            return self._call_with_retry(feature, model, do_call)
        except AIUnavailable:
            ok = False
            raise
        except Exception:
            ok = False
            raise
        finally:
            latency_ms = int((time.perf_counter() - started) * 1000)
            self._log(CallRecord(
                feature=feature, model=model, billing=self._billing(model),
                prompt_tokens=sum(len(d) for d in documents) // 4,
                cached_tokens=None, completion_tokens=None,
                audio_seconds=None, chars=None,
                est_rm=estimate_rm(model,
                                   prompt_tokens=len(query) // 4 +
                                   sum(len(d) for d in documents) // 4),
                latency_ms=latency_ms, ok=ok,
            ))

    # -- audio ----------------------------------------------------------------

    def transcribe(self, feature: str, model: str, *, audio_path, audio_seconds=0.0) -> Any:
        import time
        self._guard_no_open_write()
        self._check_cap(model)
        started = time.perf_counter()
        ok = True
        response = None

        def do_call():
            with open(audio_path, "rb") as fh:
                return self.client.audio.transcriptions.create(
                    model=model, file=fh,
                    extra_headers=NO_CAPTURE_HEADER,
                )

        try:
            response = self._call_with_retry(feature, model, do_call)
            return response
        except Exception as exc:
            ok = False
            self._map_sdk_unavailable(exc)
            raise
        finally:
            latency_ms = int((time.perf_counter() - started) * 1000)
            self._log(CallRecord(
                feature=feature, model=model, billing=self._billing(model),
                prompt_tokens=None, cached_tokens=None, completion_tokens=None,
                audio_seconds=audio_seconds, chars=None,
                est_rm=estimate_rm(model, audio_seconds=audio_seconds),
                latency_ms=latency_ms, ok=ok,
            ))

    def speak(self, feature: str, model: str, *, text, **params) -> Any:
        import time
        self._guard_no_open_write()
        self._check_cap(model)
        started = time.perf_counter()
        ok = True
        response = None

        def do_call():
            return self.client.audio.speech.create(
                model=model, input=text,
                extra_headers=NO_CAPTURE_HEADER, **params,
            )

        try:
            response = self._call_with_retry(feature, model, do_call)
            return response
        except Exception as exc:
            ok = False
            self._map_sdk_unavailable(exc)
            raise
        finally:
            latency_ms = int((time.perf_counter() - started) * 1000)
            self._log(CallRecord(
                feature=feature, model=model, billing=self._billing(model),
                prompt_tokens=None, cached_tokens=None, completion_tokens=None,
                audio_seconds=None, chars=len(text),
                est_rm=estimate_rm(model, chars=len(text)),
                latency_ms=latency_ms, ok=ok,
            ))
