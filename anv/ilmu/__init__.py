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

import os
from dataclasses import dataclass
from typing import Any

BASE_URL = "https://api.ilmu.ai/v1"
API_TIMEOUT_SECONDS = 120.0
API_MAX_RETRIES = 2


def make_client(api_key: str | None = None):
    """The only way areas construct an ILMU client.

    OpenAI SDK, base_url https://api.ilmu.ai/v1, ILMU_API_KEY from env,
    default no-capture header, timeout and retries.
    """
    from openai import OpenAI

    key = api_key if api_key is not None else os.environ.get("ILMU_API_KEY", "")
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
    """402 (no credit) or 429 (quota) from ILMU, or the daily RM cap tripped.

    Carries a reason ("credit" | "quota" | "cap"); callers map this to the
    friendly §8.10 message, never a raw error.
    """

    def __init__(self, reason: str, detail: str = ""):
        self.reason = reason
        self.detail = detail
        super().__init__(f"AI unavailable ({reason}): {detail}")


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
        self._pending: list[CallRecord] = []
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
        """Map a 402/429 (or x-ilmu-error-code) response to AIUnavailable,
        reading the header when ILMU sends it (review fix 4)."""
        code = response.headers.get("x-ilmu-error-code", "")
        if code == "insufficient_credit" or response.status_code == 402:
            raise AIUnavailable("credit", str(response.text)[:200])
        if code in ("rate_limited", "quota_exceeded") or \
                response.status_code == 429:
            raise AIUnavailable("quota", str(response.text)[:200])
        response.raise_for_status()

    # -- logging ------------------------------------------------------------

    def _log(self, record: CallRecord) -> None:
        """Log on the wrapper's own connection.

        A caller may hold a write transaction on the store while an AI call
        runs (e.g. reader flow: insert document, then read it with the LLM).
        Opening a second connection inside that transaction would deadlock on
        SQLite's single writer, so when a write transaction is open we park
        the record and flush it on the next transaction-less log (or
        flush_now()). Never nest a write across an AI call in new code —
        this is the safety net for the shared base.
        """
        import sqlite3
        try:
            self._log_now(record)
        except sqlite3.OperationalError as exc:
            if "locked" not in str(exc).lower() and "busy" not in str(exc).lower():
                raise
            self._pending.append(record)

    _pending: list  # declared for type readers; real init in __init__

    def flush_now(self) -> None:
        """Force-drain parked records (call after the caller's txn commits)."""
        while self._pending:
            self._log_now(self._pending.pop(0))

    def _log_now(self, record: CallRecord) -> None:
        with self.store.connect() as db:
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
            # Also drain anything parked by _log while this write is open.
            while self._pending:
                parked = self._pending.pop(0)
                self.store.log_ai_call(
                    db, self.workspace_id, parked.feature, parked.model,
                    parked.billing,
                    prompt_tokens=parked.prompt_tokens,
                    cached_tokens=parked.cached_tokens,
                    completion_tokens=parked.completion_tokens,
                    audio_seconds=parked.audio_seconds,
                    chars=parked.chars,
                    est_rm=parked.est_rm,
                    latency_ms=parked.latency_ms,
                    ok=parked.ok,
                )

    def _billing(self, model: str) -> str:
        return "plan" if model in PLAN_MODELS else "payg"

    def _check_cap(self, model: str) -> None:
        """Review fix 4: enforce the daily RM cap before a PAYG call.

        Sums today's successful PAYG est_rm for this workspace and raises
        AIUnavailable('cap') if the next call would cross the limit.
        Plan-billed models are never capped.
        """
        if model in PLAN_MODELS:
            return
        import datetime
        from anv import config
        today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
        cap = (config.demo_daily_cap_rm() if self.workspace_id == "demo"
               else config.real_daily_cap_rm())
        with self.store.connect() as db:
            spent = db.execute(
                "SELECT COALESCE(SUM(est_rm), 0) FROM ai_calls"
                " WHERE workspace_id = ? AND billing = 'payg' AND ok = 1"
                " AND substr(at, 1, 10) = ?",
                (self.workspace_id, today),
            ).fetchone()[0]
        if spent >= cap:
            raise AIUnavailable(
                "cap",
                f"workspace {self.workspace_id} spent RM{spent:.2f} today,"
                f" cap RM{cap:.2f}",
            )

    @staticmethod
    def _map_sdk_unavailable(exc: Exception) -> None:
        """SDK exceptions carry status_code; map 402/429 to AIUnavailable so
        callers show the friendly message (review fix 4)."""
        status = getattr(exc, "status_code", None) or getattr(
            getattr(exc, "response", None), "status_code", None)
        if status in (402, 429):
            reason = "credit" if status == 402 else "quota"
            raise AIUnavailable(reason, str(exc)[:200]) from exc

    # -- chat ---------------------------------------------------------------

    def chat(self, feature: str, model: str, *, messages, **params) -> Any:
        """One chat completion. Returns the response object; logs the call."""
        import time
        self._check_cap(model)
        started = time.perf_counter()
        ok = True
        response = None
        try:
            response = self.client.chat.completions.create(
                model=model, messages=messages,
                extra_headers=NO_CAPTURE_HEADER, **params,
            )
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
        started = time.perf_counter()
        ok = True
        response = None
        try:
            response = self.client.embeddings.create(
                model=model, input=inputs,
                extra_headers=NO_CAPTURE_HEADER,
            )
            return response
        except Exception:
            ok = False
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
        SDK surface, so this uses httpx directly.
        Returns the parsed JSON body: {"results": [{"index": i, "score": s}]}.
        """
        import json as _json
        import time
        import httpx

        url = f"{self.base_url}/rerank"
        payload = {"model": model, "query": query, "documents": documents,
                   "top_n": top_n}
        started = time.perf_counter()
        ok = True
        status = None
        body_text = None
        response = None
        try:
            response = httpx.post(
                url, json=payload,
                headers=self._headers(), timeout=self.timeout,
            )
            status = response.status_code
            if status >= 400 or response.headers.get("x-ilmu-error-code"):
                self._raise_unavailable(response)
            return response.json()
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
        started = time.perf_counter()
        ok = True
        response = None
        try:
            with open(audio_path, "rb") as fh:
                response = self.client.audio.transcriptions.create(
                    model=model, file=fh,
                    extra_headers=NO_CAPTURE_HEADER,
                )
            return response
        except Exception:
            ok = False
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
        started = time.perf_counter()
        ok = True
        response = None
        try:
            response = self.client.audio.speech.create(
                model=model, input=text,
                extra_headers=NO_CAPTURE_HEADER, **params,
            )
            return response
        except Exception:
            ok = False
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
