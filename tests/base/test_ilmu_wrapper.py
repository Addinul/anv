"""ILMU wrapper: logging, headers, cost estimation, fail-alone (shared base)."""

from __future__ import annotations

import pytest

from anv.ilmu import RATES, IlmuWrapper, estimate_rm
from tests.conftest import FakeIlmuClient


def make_wrapper(store, fake_client, workspace_id="real"):
    return IlmuWrapper(fake_client, store, workspace_id)


def test_chat_logs_tokens_and_cost(store, fake_client):
    wrapper = make_wrapper(store, fake_client)
    response = wrapper.chat("quick-question", "ilmu-glm-5.3-flash",
                            messages=[{"role": "user", "content": "hi"}])
    assert response.choices[0].message.content == "{}"
    with store.connect() as db:
        row = db.execute(
            "SELECT feature, model, billing, prompt_tokens, cached_tokens,"
            " completion_tokens, est_rm, ok, no_capture FROM ai_calls"
        ).fetchone()
    assert row[0] == "quick-question"
    assert row[1] == "ilmu-glm-5.3-flash"
    assert row[2] == "plan"          # flash bills to plan quota (§7.3)
    assert row[3] == 100 and row[4] == 20 and row[5] == 50
    assert row[7] == 1 and row[8] == 1
    # PAYG-equivalent cost: 80 charged + 20 cached input, 50 output
    expected = round((80 * 0.55 + 20 * 0.10 + 50 * 1.85) / 1_000_000, 6)
    assert row[6] == expected


def test_failure_is_logged_not_swallowed(store, fake_client):
    wrapper = make_wrapper(store, fake_client)
    fake_client.fail_next = True
    with pytest.raises(RuntimeError):
        wrapper.chat("reader", "ilmu-mini-v3.3",
                     messages=[{"role": "user", "content": "doc"}])
    with store.connect() as db:
        ok = db.execute("SELECT ok FROM ai_calls").fetchone()[0]
    assert ok == 0


def test_embed_logs(store, fake_client):
    wrapper = make_wrapper(store, fake_client)
    wrapper.embed("index", "ilmu-embedding-v1", inputs=["para one", "para two"])
    with store.connect() as db:
        row = db.execute("SELECT model, billing FROM ai_calls").fetchone()
    assert tuple(row) == ("ilmu-embedding-v1", "payg")


def test_tts_charges_by_chars(store, fake_client, tmp_path):
    wrapper = make_wrapper(store, fake_client)
    wrapper.speak("digest", "ilmu-tts-v2.1", text="x" * 1500)
    with store.connect() as db:
        chars, est = db.execute("SELECT chars, est_rm FROM ai_calls").fetchone()
    assert chars == 1500
    assert est == pytest.approx(0.12)   # 1.5 × RM0.08 per 1k


def test_asr_charges_by_seconds(store, fake_client, tmp_path):
    audio = tmp_path / "note.webm"
    audio.write_bytes(b"...")
    wrapper = make_wrapper(store, fake_client)
    wrapper.transcribe("voice-note", "ilmu-asr-v4.2", audio_path=audio,
                       audio_seconds=60.0)
    with store.connect() as db:
        secs, est = db.execute(
            "SELECT audio_seconds, est_rm FROM ai_calls").fetchone()
    assert secs == 60.0
    assert est == pytest.approx(0.012)  # 60 × RM0.0002


def test_no_capture_header_on_every_call(store, fake_client):
    """The fake client asserts the header; this proves all four routes hit it."""
    wrapper = make_wrapper(store, fake_client)
    audio = store.path.parent / "note.webm"
    audio.write_bytes(b"...")
    wrapper.chat("f", "ilmu-glm-5.3-flash", messages=[])
    wrapper.embed("f", "ilmu-embedding-v1", inputs=["x"])
    wrapper.transcribe("f", "ilmu-asr-v4.2", audio_path=audio)
    wrapper.speak("f", "ilmu-tts-v2.1", text="x")
    assert len(fake_client.calls) == 4
    audio.unlink(missing_ok=True)


def test_estimate_rm_table():
    # flash: 1M charged input + 0.5M output
    assert estimate_rm("ilmu-glm-5.3-flash", prompt_tokens=1_000_000,
                       cached_tokens=0, completion_tokens=500_000) == \
        pytest.approx(0.55 + 0.925)
    # cached input billed at the cached rate
    assert estimate_rm("ilmu-mini-v3.3", prompt_tokens=1_000_000,
                       cached_tokens=1_000_000, completion_tokens=0) == \
        pytest.approx(0.02)
    assert set(RATES) == {
        "ilmu-glm-5.3", "ilmu-glm-5.3-flash", "ilmu-mini-v3.3",
        "ilmu-vision-v1.3", "ilmu-v3.1", "ilmu-embedding-v1", "bge-m3",
        "bge-reranker", "ilmu-asr-v4.2", "ilmu-tts-v2.1",
    }
