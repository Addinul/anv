"""anv_sync.py (Wave 2): the laptop folder mirror, tested against an
httpx MockTransport and a tmp_path library. No network, no real data."""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

import httpx
import pytest

import scripts.anv_sync as sync

PDF = b"%PDF-1.4 fictional judgment body"


def _sha(data: bytes = PDF) -> str:
    return hashlib.sha256(data).hexdigest()


def _handler(state: dict, paths: list[str], documents=None):
    """MockTransport handler: /folders returns the given paths for one
    document; /inbox records uploads; /pdf serves the bytes."""
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/demo/inbox":
            state["uploaded"] += 1
            state["read"] += 0
            return httpx.Response(200, json=[{"document_id": 1}])
        if path == "/api/demo/documents/1/read":
            state["read"] += 1
            return httpx.Response(200, json={"ok": True})
        if "/index" in path:
            state["indexed"] += 1
            return httpx.Response(200, json={"ok": True})
        if path == "/api/demo/folders":
            return httpx.Response(200, json=[{
                "document_id": 1,
                "file_name": "A Fictional Case [2099] 1 ANV-TEST 1.pdf",
                "sha256": _sha(),
                "paths": paths,
            }])
        if path == "/api/demo/documents/1/pdf":
            state["downloaded"] += 1
            return httpx.Response(200, content=PDF)
        return httpx.Response(404)
    return handler


def _factory(state: dict, paths: list[str]):
    return lambda url: httpx.Client(
        transport=httpx.MockTransport(_handler(state, paths)),
        base_url=url)


@pytest.fixture()
def env(tmp_path):
    """watch + library folders and a fresh state dict."""
    watch = tmp_path / "Inbox"
    library = tmp_path / "Library"
    watch.mkdir()
    return watch, library, {"seen": {}, "links": []}


def _drop(watch: Path, name="case.pdf", data=PDF) -> Path:
    path = watch / name
    path.write_bytes(data)
    # not "still being written": mtime older than the 3-second window
    old = time.time() - 10
    os.utime(path, (old, old))
    return path


# -- cycle: upload + link ----------------------------------------------------------


def test_new_pdf_uploaded_once_and_linked(env):
    watch, library, state = env
    _drop(watch)
    calls = {"uploaded": 0, "read": 0, "indexed": 0, "downloaded": 0}
    client = _factory(calls, ["Criminal Law & Procedure/Bail",
                              "By year/2099"])("http://test")
    sync.one_cycle(client, "demo", watch, library, state, move=False)
    assert calls["uploaded"] == 1
    assert calls["read"] == 1 and calls["indexed"] == 1
    # one copy in _All files (local — no download needed) + hard links
    stored = library / "_All files" / f"{_sha()}.pdf"
    assert stored.exists()
    assert calls["downloaded"] == 0
    link = library / "Criminal Law & Procedure" / "Bail" / \
        "A Fictional Case [2099] 1 ANV-TEST 1.pdf"
    assert link.exists()
    assert os.path.samefile(stored, link)   # a real hard link
    # a second cycle does not upload again
    sync.one_cycle(client, "demo", watch, library, state, move=False)
    assert calls["uploaded"] == 1


def test_non_pdf_ignored(env):
    watch, library, state = env
    (watch / "photo.jpg").write_bytes(b"jpeg bytes")
    (watch / "notes.txt").write_text("hello")
    calls = {"uploaded": 0, "read": 0, "indexed": 0, "downloaded": 0}
    client = _factory(calls, [])("http://test")
    summary = sync.one_cycle(client, "demo", watch, library, state,
                             move=False)
    assert calls["uploaded"] == 0
    assert (watch / "photo.jpg").exists()
    assert summary == "Nothing new to file."


def test_file_being_written_is_skipped(env):
    watch, library, state = env
    path = watch / "downloading.pdf"
    path.write_bytes(PDF)      # mtime is now: still "being written"
    calls = {"uploaded": 0, "read": 0, "indexed": 0, "downloaded": 0}
    client = _factory(calls, [])("http://test")
    sync.one_cycle(client, "demo", watch, library, state, move=False)
    assert calls["uploaded"] == 0


def test_download_from_server_when_not_local(env):
    """Files uploaded from his iPhone appear too: the PDF is downloaded
    from the server when no local copy exists."""
    watch, library, state = env
    calls = {"uploaded": 0, "read": 0, "indexed": 0, "downloaded": 0}
    client = _factory(calls, ["Evidence"])("http://test")
    sync.one_cycle(client, "demo", watch, library, state, move=False)
    assert calls["downloaded"] == 1
    assert (library / "_All files" / f"{_sha()}.pdf").exists()
    assert (library / "Evidence" /
            "A Fictional Case [2099] 1 ANV-TEST 1.pdf").exists()


def test_copy_fallback_when_link_fails(env, monkeypatch):
    """os.link failing (another drive, FAT) falls back to shutil.copy2."""
    watch, library, state = env
    _drop(watch)
    calls = {"uploaded": 0, "read": 0, "indexed": 0, "downloaded": 0}

    def broken_link(src, dest):
        raise OSError("cross-device link")

    monkeypatch.setattr(os, "link", broken_link)
    client = _factory(calls, ["Evidence/Witnesses"])("http://test")
    sync.one_cycle(client, "demo", watch, library, state, move=False)
    dest = library / "Evidence" / "Witnesses" / \
        "A Fictional Case [2099] 1 ANV-TEST 1.pdf"
    assert dest.exists() and dest.read_bytes() == PDF


# -- stale links + --move -----------------------------------------------------------


def test_stale_link_removed(env):
    watch, library, state = env
    _drop(watch)
    calls = {"uploaded": 0, "read": 0, "indexed": 0, "downloaded": 0}
    paths = ["Tort & Negligence/Negligence", "By year/2099"]
    client = _factory(calls, paths)("http://test")
    sync.one_cycle(client, "demo", watch, library, state, move=False)
    stale = library / "Tort & Negligence" / "Negligence" / \
        "A Fictional Case [2099] 1 ANV-TEST 1.pdf"
    assert stale.exists()
    # the server drops the Tort path; the link goes, the rest stays
    client = _factory(calls, ["By year/2099"])("http://test")
    sync.one_cycle(client, "demo", watch, library, state, move=False)
    assert not stale.exists()
    assert (library / "By year" / "2099" /
            "A Fictional Case [2099] 1 ANV-TEST 1.pdf").exists()
    assert (library / "_All files" / f"{_sha()}.pdf").exists()


def test_stale_removal_never_touches_unknown_files(env):
    """Only links listed in the state file are pruned — anything else in
    the same folder stays."""
    watch, library, state = env
    _drop(watch)
    calls = {"uploaded": 0, "read": 0, "indexed": 0, "downloaded": 0}
    mine = library / "By year" / "2099" / "My own judgment.pdf"
    mine.parent.mkdir(parents=True)
    mine.write_bytes(b"%PDF-1.4 user's own file")
    client = _factory(calls, ["By year/2099"])("http://test")
    sync.one_cycle(client, "demo", watch, library, state, move=False)
    client = _factory(calls, [])("http://test")   # server empties paths
    sync.one_cycle(client, "demo", watch, library, state, move=False)
    assert mine.exists()


def test_move_deletes_source_only_after_linking(env):
    watch, library, state = env
    source = _drop(watch)
    calls = {"uploaded": 0, "read": 0, "indexed": 0, "downloaded": 0}
    # no paths yet: the file is uploaded but NOT moved
    client = _factory(calls, [])("http://test")
    sync.one_cycle(client, "demo", watch, library, state, move=True)
    assert source.exists()
    # now it is linked into a law-area folder: the source goes
    client = _factory(calls, ["Criminal Law & Procedure/Bail"])(
        "http://test")
    sync.one_cycle(client, "demo", watch, library, state, move=True)
    assert not source.exists()
    assert (library / "Criminal Law & Procedure" / "Bail" /
            "A Fictional Case [2099] 1 ANV-TEST 1.pdf").exists()


def test_move_keeps_file_with_only_by_year_paths(env):
    """A document filed only by year has no law-area folder yet: the
    source stays in the Inbox (--move needs a law-area folder)."""
    watch, library, state = env
    source = _drop(watch)
    calls = {"uploaded": 0, "read": 0, "indexed": 0, "downloaded": 0}
    client = _factory(calls, ["By year/2099"])("http://test")
    sync.one_cycle(client, "demo", watch, library, state, move=True)
    assert source.exists()


# -- state, README, safety ----------------------------------------------------------


def test_state_file_written_and_dedupe_by_sha(env, tmp_path):
    watch, library, state = env
    _drop(watch, "one.pdf")
    _drop(watch, "copy.pdf")     # same bytes: same sha
    calls = {"uploaded": 0, "read": 0, "indexed": 0, "downloaded": 0}
    client = _factory(calls, ["Evidence"])("http://test")
    sync.one_cycle(client, "demo", watch, library, state, move=False)
    sync.save_state(library / sync.STATE_NAME, state)
    loaded = sync.load_state(library / sync.STATE_NAME)
    assert len(loaded["seen"]) == 1
    assert calls["uploaded"] == 2      # each file tried once
    # re-loading state: the same sha is never uploaded again
    sync.one_cycle(client, "demo", watch, library, loaded, move=False)
    assert calls["uploaded"] == 2


def test_readme_written(env):
    watch, library, _ = env
    calls = {"uploaded": 0, "read": 0, "indexed": 0, "downloaded": 0}
    client = _factory(calls, [])("http://test")
    sync.write_readme(library)
    readme = library / "README.txt"
    assert readme.exists()
    assert "hard links" in readme.read_text(encoding="utf-8")
    assert "extra" in readme.read_text(encoding="utf-8")


def test_unsafe_server_paths_rejected():
    assert not sync.is_safe_relpath("../escape")
    assert not sync.is_safe_relpath("/abs")
    assert not sync.is_safe_relpath("C:/windows")
    assert not sync.is_safe_relpath("")
    assert sync.is_safe_relpath("Civil Procedure/Judgments")


def test_batch_summary_line(env, capsys):
    watch, library, state = env
    _drop(watch)
    calls = {"uploaded": 0, "read": 0, "indexed": 0, "downloaded": 0}
    client = _factory(calls, ["Evidence"])("http://test")
    summary = sync.one_cycle(client, "demo", watch, library, state,
                             move=False)
    assert summary == "Filed 1 file."
    out = capsys.readouterr().out
    assert "Filed A Fictional Case [2099] 1 ANV-TEST 1.pdf into 1" \
        " folders" in out
