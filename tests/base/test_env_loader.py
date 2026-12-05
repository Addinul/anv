"""R1: the .env loader — never overrides, never prints, no key leak."""

from __future__ import annotations

from pathlib import Path

from anv.env import load_env


def test_loads_env_file(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("TEST_VAR_A=hello\n# comment\nTEST_VAR_B='quoted'\n",
                   encoding="utf-8")
    monkeypatch.delenv("TEST_VAR_A", raising=False)
    monkeypatch.delenv("TEST_VAR_B", raising=False)
    applied = load_env(env)
    import os
    assert os.environ["TEST_VAR_A"] == "hello"
    assert os.environ["TEST_VAR_B"] == "quoted"
    assert applied == {"TEST_VAR_A": "hello", "TEST_VAR_B": "quoted"}


def test_never_overrides_existing(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("TEST_KEEP=azure_wins\n", encoding="utf-8")
    monkeypatch.setenv("TEST_KEEP", "already-set")
    applied = load_env(env)
    import os
    assert os.environ["TEST_KEEP"] == "already-set"
    assert applied == {}


def test_missing_file_is_noop(tmp_path):
    assert load_env(tmp_path / "nope.env") == {}


def test_malformed_lines_skipped(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("BROKEN LINE\n=noname\nGOOD=1\n", encoding="utf-8")
    monkeypatch.delenv("GOOD", raising=False)
    applied = load_env(env)
    assert applied == {"GOOD": "1"}


def test_returned_values_can_be_checked_without_printing(tmp_path):
    """The loader returns names/values only to the caller; nothing in
    this module writes them anywhere. Sanity: the source has no print."""
    src = Path(__vfile := __import__("anv").env.__file__).read_text(
        encoding="utf-8")
    assert "print(" not in src
