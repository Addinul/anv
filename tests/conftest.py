"""Shared fixtures: temp store, fake ILMU client, test app."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from anv.store import Store


@pytest.fixture()
def store(tmp_path: Path) -> Store:
    s = Store(tmp_path / "test.db")
    with s.connect() as db:
        s.init_schema(db)
    return s


# -- fake ILMU client (spec §7.1: replays recorded responses) -----------------


@dataclass
class RecordedCall:
    kind: str                 # chat | embeddings | transcriptions | speech
    model: str
    kwargs: dict[str, Any] = field(default_factory=dict)


class _Completions:
    def __init__(self, outer):
        self.outer = outer

    def create(self, **kwargs):
        outer = self.outer
        outer._check_headers(kwargs)
        outer.calls.append(RecordedCall("chat", kwargs.get("model", ""), kwargs))
        if outer.fail_next:
            outer.fail_next = False
            raise RuntimeError("ILMU unavailable")
        return outer.chat_response


class _Embeddings:
    def __init__(self, outer):
        self.outer = outer

    def create(self, **kwargs):
        outer = self.outer
        outer._check_headers(kwargs)
        outer.calls.append(RecordedCall("embeddings", kwargs.get("model", ""), kwargs))
        if outer.fail_next:
            outer.fail_next = False
            raise RuntimeError("ILMU unavailable")
        # one embedding per input, deterministic per first input text
        inputs = kwargs.get("input", [])
        if isinstance(inputs, str):
            inputs = [inputs]
        seed = sum(ord(c) for c in str(inputs[0])) % 97 if inputs else 1
        dim = outer.embed_dim
        data = [SimpleNamespace(
            embedding=[((seed + i + j) % 7) / 7.0 for j in range(dim)])
            for i in range(len(inputs))]
        return SimpleNamespace(
            data=data, usage=SimpleNamespace(total_tokens=12))


class _Transcriptions:
    def __init__(self, outer):
        self.outer = outer

    def create(self, **kwargs):
        outer = self.outer
        outer._check_headers(kwargs)
        outer.calls.append(RecordedCall("transcriptions", kwargs.get("model", ""), kwargs))
        if outer.fail_next:
            outer.fail_next = False
            raise RuntimeError("ILMU unavailable")
        return SimpleNamespace(text="noted")


class _Speech:
    def __init__(self, outer):
        self.outer = outer

    def create(self, **kwargs):
        outer = self.outer
        outer._check_headers(kwargs)
        outer.calls.append(RecordedCall("speech", kwargs.get("model", ""), kwargs))
        return SimpleNamespace(content=b"mp3-bytes")


class FakeIlmuClient:
    """Records every call; returns canned responses. Asserts the no-capture
    header on every request (spec §7.3)."""

    def __init__(self):
        self.calls: list[RecordedCall] = []
        self.chat_response = self._chat_response("{}")
        self.embed_response = SimpleNamespace(
            data=[SimpleNamespace(embedding=[0.1, 0.2, 0.3])],
            usage=SimpleNamespace(total_tokens=12),
        )
        self.fail_next = False
        self.embed_dim = 3
        self.chat = SimpleNamespace(completions=_Completions(self))
        self.embeddings = _Embeddings(self)
        self.audio = SimpleNamespace(
            transcriptions=_Transcriptions(self), speech=_Speech(self),
        )

    @staticmethod
    def _chat_response(text: str) -> Any:
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
            usage=SimpleNamespace(
                prompt_tokens=100, completion_tokens=50,
                prompt_tokens_details=SimpleNamespace(cached_tokens=20),
            ),
        )

    def _check_headers(self, kwargs):
        headers = kwargs.get("extra_headers") or {}
        assert headers.get("X-ILMU-No-Capture") == "true", \
            "every ILMU call must send X-ILMU-No-Capture: true"


@pytest.fixture()
def fake_client() -> FakeIlmuClient:
    return FakeIlmuClient()


@pytest.fixture()
def rerank_server(store, monkeypatch):
    """Mock httpx.post for /v1/rerank (review fix 2): records requests,
    returns ranked results, asserts the no-capture header, can 402/429."""
    import httpx

    state = {"calls": [], "status": 200, "body": None}

    class FakeResponse:
        def __init__(self, status_code, body):
            self.status_code = status_code
            self._body = body
            self.headers = {}
            self.text = str(body)

        def raise_for_status(self):
            if self.status_code >= 400:
                raise httpx.HTTPStatusError("err", request=None, response=self)

        def json(self):
            return self._body

    def fake_post(url, json=None, headers=None, timeout=None):
        assert "X-ILMU-No-Capture" in (headers or {}), \
            "rerank must send the no-capture header"
        state["calls"].append({"url": url, "json": json, "headers": headers})
        body = state["body"] if state["body"] is not None else {
            # ILMU rerank response shape: results[].index + relevance_score
            "results": [
                {"index": 1, "relevance_score": 0.9},
                {"index": 0, "relevance_score": 0.4},
            ]
        }
        return FakeResponse(state["status"], body)

    monkeypatch.setattr(httpx, "post", fake_post)
    return state


@pytest.fixture()
def app(store: Store):
    from anv.api import create_app

    return create_app(store)


@pytest.fixture()
def client(app):
    from fastapi.testclient import TestClient

    return TestClient(app)


def recorded(path: Path, name: str) -> Any:
    """Load a recorded-response fixture (spec §13.2 tests/fixtures/)."""
    return json.loads((path / "fixtures" / name).read_text(encoding="utf-8"))
