"""Single wrapper for every ILMU API call.

Rules (spec §7.3, §8.8, §13.3, §13.4):
- one API key, base URL https://api.ilmu.ai/v1, via the openai SDK;
- every request sends header X-ILMU-No-Capture: true;
- every call is logged to ai_calls (tokens from the usage object, est_rm from
  the rates table, billing plan/payg, latency, ok, no_capture);
- model IDs and rates are exact as written on ILMU's pricing page (5 Dec 2026).

The wrapper takes a `client` object (anything openai-compatible). Tests pass a
fake client that replays recorded responses (spec §7.1); the app passes
IlmuClient().chat(...) etc. — never construct an SDK client here per call.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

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

# Models billed to plan quota instead of PAYG (spec §7.3: verify day 1).
PLAN_MODELS = {"ilmu-glm-5.3-flash"}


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

    def __init__(self, client, store, workspace_id: str):
        self.client = client          # openai-compatible (real or fake)
        self.store = store
        self.workspace_id = workspace_id
        self._pending: list[CallRecord] = []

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

    # -- chat ---------------------------------------------------------------

    def chat(self, feature: str, model: str, *, messages, **params) -> Any:
        """One chat completion. Returns the response object; logs the call."""
        import time
        started = time.perf_counter()
        ok = True
        response = None
        try:
            response = self.client.chat.completions.create(
                model=model, messages=messages,
                extra_headers=NO_CAPTURE_HEADER, **params,
            )
            return response
        except Exception:
            ok = False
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

    def rerank(self, feature: str, model: str, *, query, documents) -> Any:
        """bge-reranker: client-side convention is a chat-style call with the
        query and candidate texts; adapt here if ILMU exposes a rerank route."""
        return self.chat(feature, model, messages=[
            {"role": "system", "content": "rerank"},
            {"role": "user", "content": query},
        ], documents=documents)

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
