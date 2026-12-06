"""ANV folder sync — real folders on the laptop (Wave 2).

Works like the study-buddy drop folder: a visible Inbox you drop
downloads into; each cycle uploads new PDFs to ANV, then mirrors the
ANV library on disk — one copy of each PDF at <library>/_All files/
and hard links (same drive; a plain copy across drives) in
"<Law area>/<Sub-topic>/", "By court/<court>", "By year/<yyyy>" and
"Clients/<client>" folders. One plain line per action and per batch.

Standard library + httpx only.

Examples:
    python scripts/anv_sync.py --workspace demo --once
    python scripts/anv_sync.py --workspace real --move
    python scripts/anv_sync.py --workspace demo \
        --watch "$HOME/Downloads/ANV" --library "$HOME/Documents/ANV Library"
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Any

import httpx

DEFAULT_URL = "https://anv-app.azurewebsites.net"
DEFAULT_WATCH = "~/Documents/ANV Library/Inbox"
DEFAULT_LIBRARY = "~/Documents/ANV Library"
STATE_NAME = ".anv_sync.json"
ALL_FILES = "_All files"
README_NAME = "README.txt"
STABLE_SECONDS = 3.0

README_TEXT = """ANV Library
===========

Every case file appears in several folders (its law area, its court,
its year, and its client) but each PDF is stored only once, in
"_All files" — the other copies are hard links, so nothing uses extra
disk space. Deleting a link only removes it from that folder; the file
itself lives on until the copy in "_All files" is deleted.

This folder tree is kept in sync with the ANV web app by
scripts/anv_sync.py. Files you drop into the Inbox folder are uploaded,
read and indexed, then filed here. Do not edit ".anv_sync.json" — it
remembers which links the script made.
"""


# -- small helpers -------------------------------------------------------------


def expand(p: str) -> Path:
    return Path(p).expanduser().resolve()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_stable(path: Path) -> bool:
    """True when the file hasn't changed size and was last written more
    than 3 seconds ago (a download still in progress isn't picked up)."""
    try:
        st1 = path.stat()
        time.sleep(0.05)
        st2 = path.stat()
    except OSError:
        return False
    if st1.st_size != st2.st_size:
        return False
    return (time.time() - st2.st_mtime) >= STABLE_SECONDS


def load_state(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"seen": {}, "links": []}


def save_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    tmp.replace(path)


def is_safe_relpath(rel: str) -> bool:
    """Server paths are ours, but never trust them blindly: reject
    absolute paths, drive letters and '..' segments."""
    if not rel or rel.startswith(("/", "\\")):
        return False
    if ":" in rel:
        return False
    parts = rel.split("/")
    if ".." in parts or any(not p.strip() for p in parts):
        return False
    return True


def link_or_copy(source: Path, dest: Path) -> None:
    """Hard link to the _All files copy (no extra space); falls back to
    shutil.copy2 when linking fails (e.g. another drive)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        return
    try:
        os.link(source, dest)
    except OSError:
        shutil.copy2(source, dest)


# -- server calls --------------------------------------------------------------


def login(client: httpx.Client, password: str) -> bool:
    r = client.post("/api/real/login", json={"password": password})
    return r.status_code == 200


def upload_pdf(client: httpx.Client, ws: str, path: Path) -> int | None:
    """POST the PDF to the inbox, then read + index it. Returns the
    document id (None when the upload fails)."""
    with open(path, "rb") as fh:
        r = client.post(f"/api/{ws}/inbox",
                        files={"files": (path.name, fh,
                                         "application/pdf")})
    if r.status_code != 200:
        print(f"error: upload failed for {path.name} "
              f"({r.status_code})")
        return None
    try:
        doc_id = r.json()[0].get("document_id")
    except (ValueError, IndexError, AttributeError):
        return None
    if not doc_id:
        return None
    client.post(f"/api/{ws}/documents/{doc_id}/read")
    client.post(f"/api/{ws}/index?document_id={doc_id}")
    return doc_id


def fetch_folders(client: httpx.Client, ws: str) -> list[dict] | None:
    r = client.get(f"/api/{ws}/folders")
    if r.status_code != 200:
        print(f"error: could not fetch the folder list ({r.status_code})")
        return None
    return r.json()


def ensure_pdf(client: httpx.Client, ws: str, all_files: Path, sha: str,
               doc_id: int, local: Path | None) -> Path | None:
    """One copy at <library>/_All files/<sha>.pdf — the local file when
    we have one, else downloaded from the server (iPhone uploads)."""
    dest = all_files / f"{sha}.pdf"
    if dest.exists():
        return dest
    all_files.mkdir(parents=True, exist_ok=True)
    if local is not None and local.exists():
        shutil.copy2(local, dest)
        return dest
    r = client.get(f"/api/{ws}/documents/{doc_id}/pdf")
    if r.status_code != 200:
        print(f"error: could not download document {doc_id} "
              f"({r.status_code})")
        return None
    dest.write_bytes(r.content)
    return dest


# -- the cycle -----------------------------------------------------------------


def find_new_pdfs(watch: Path, seen: dict) -> list[tuple[Path, str]]:
    """(path, sha) for new stable PDFs: other file types ignored,
    still-writing files skipped, already-uploaded hashes skipped."""
    if not watch.exists():
        return []
    found: list[tuple[Path, str]] = []
    for path in sorted(watch.iterdir()):
        if not path.is_file() or path.suffix.lower() != ".pdf":
            continue
        if not is_stable(path):
            continue
        sha = sha256_file(path)
        if seen.get(sha, {}).get("uploaded"):
            continue
        found.append((path, sha))
    return found


def sync_folders(client: httpx.Client, ws: str, library: Path,
                 state: dict, *, move: bool) -> list[str]:
    """Mirror the server's folder list on disk. Returns the filed file
    names, one plain line printed per action along the way."""
    documents = fetch_folders(client, ws)
    if documents is None:
        return []
    all_files = library / ALL_FILES
    seen: dict = state.setdefault("seen", {})
    state.setdefault("links", [])
    filed: list[str] = []
    local_by_sha = {info.get("sha256"): Path(info["source"])
                    for info in seen.values()
                    if info.get("source") and not info.get("moved")
                    and Path(info["source"]).exists()}

    current_paths: set[str] = set()
    for doc in documents:
        did = doc.get("document_id")
        sha = doc.get("sha256")
        name = doc.get("file_name")
        # files marked not-a-legal-document never reach the library
        if str(doc.get("doc_type") or "").strip().lower() == "unrelated":
            continue
        rels = [r for r in doc.get("paths") or [] if is_safe_relpath(r)]
        if not (did and sha and name):
            continue
        source = ensure_pdf(client, ws, all_files, sha, did,
                            local_by_sha.get(sha))
        if source is None:
            continue
        current_paths.add(f"{ALL_FILES}/{sha}.pdf")
        made_links: list[str] = []
        for rel in rels:
            dest = library.joinpath(*rel.split("/")) / name
            link_or_copy(source, dest)
            current_paths.add(dest.relative_to(library).as_posix())
            made_links.append(rel)
        if made_links:
            filed.append(name)
            print(f"Filed {name} into {len(made_links)} folders")
        # --move: the Inbox file goes only after it is uploaded AND
        # linked into at least one law-area folder
        if move:
            info = seen.get(sha)
            if info and info.get("source") and not info.get("moved") \
                    and made_links:
                has_area = any(
                    not rel.startswith((ALL_FILES, "By court",
                                        "By year"))
                    for rel in made_links)
                if has_area:
                    src = Path(info["source"])
                    if src.exists():
                        src.unlink()
                        info["moved"] = True
                        print(f"removed {src.name} from the Inbox "
                              f"(filed)")

    # stale links we made earlier that the server no longer lists —
    # only paths recorded in the state file, never anything else. The
    # stored copy itself (<library>/_All files/<sha>.pdf) is never a
    # "stale link" even though a hard link is the same file.
    for entry in state["links"]:
        rel = entry.get("path")
        if not rel or rel in current_paths or \
                rel.startswith(f"{ALL_FILES}/"):
            continue
        target = library.joinpath(*rel.split("/"))
        if target.exists():
            target.unlink()
            print(f"removed stale link {rel}")

    state["links"] = [
        {"path": rel, "sha256": _sha_for(rel, documents)}
        for rel in sorted(current_paths)]
    return filed


def _sha_for(rel: str, documents: list[dict]) -> str | None:
    if rel.startswith(f"{ALL_FILES}/"):
        return rel[len(f"{ALL_FILES}/"):-4]
    for doc in documents:
        if doc.get("file_name") and rel.endswith("/" + doc["file_name"]):
            return doc.get("sha256")
    return None


def one_cycle(client: httpx.Client, ws: str, watch: Path, library: Path,
              state: dict, *, move: bool) -> str:
    """One watch cycle. Returns the one-line batch summary."""
    seen: dict = state.setdefault("seen", {})
    new_files = find_new_pdfs(watch, seen)
    for path, sha in new_files:
        doc_id = upload_pdf(client, ws, path)
        if doc_id is None:
            continue
        seen[sha] = {"source": str(path), "sha256": sha,
                     "document_id": doc_id, "uploaded": True}
    filed = sync_folders(client, ws, library, state, move=move)
    return (f"Filed {len(filed)} "
            f"{'file' if len(filed) == 1 else 'files'}." if filed
            else "Nothing new to file.")


def write_readme(library: Path) -> None:
    library.mkdir(parents=True, exist_ok=True)
    readme = library / README_NAME
    if not readme.exists():
        readme.write_text(README_TEXT, encoding="utf-8")


def make_client(base_url: str) -> httpx.Client:
    """The transport is injectable for tests (httpx.MockTransport)."""
    return httpx.Client(base_url=base_url, timeout=120.0,
                        follow_redirects=True)


def main(argv: list[str] | None = None,
         client_factory=make_client) -> int:
    ap = argparse.ArgumentParser(
        description="Mirror the ANV library into real folders on disk.")
    ap.add_argument("--url", default=DEFAULT_URL)
    ap.add_argument("--workspace", choices=("demo", "real"),
                    default="demo")
    ap.add_argument("--watch", default=DEFAULT_WATCH,
                    help="folder to watch for new PDFs")
    ap.add_argument("--library", default=DEFAULT_LIBRARY,
                    help="root of the on-disk library")
    ap.add_argument("--interval", type=float, default=10,
                    help="seconds between cycles when watching")
    ap.add_argument("--once", action="store_true",
                    help="run one cycle and exit")
    ap.add_argument("--move", action="store_true",
                    help="delete each source file from --watch after it"
                         " is uploaded and filed")
    ap.add_argument("--google", action="store_true",
                    help="also push confirmed events into Google"
                         " Calendar (scripts/anv_calendar.py, one-time"
                         " --authorize; no token ever leaves the laptop)")
    args = ap.parse_args(argv)

    watch = expand(args.watch)
    library = expand(args.library)
    watch.mkdir(parents=True, exist_ok=True)
    write_readme(library)
    state_path = library / STATE_NAME
    state = load_state(state_path)
    push_google = None
    if args.google:
        from scripts.anv_calendar import sync_confirmed
        push_google = sync_confirmed

    with client_factory(args.url) as client:
        if args.workspace == "real":
            password = os.environ.get("ANV_PASSWORD", "")
            if not password:
                print("error: set ANV_PASSWORD for the real workspace")
                return 2
            if not login(client, password):
                print("error: could not log in to the real workspace")
                return 2
        if args.once:
            summary = one_cycle(client, args.workspace, watch, library,
                                state, move=args.move)
            if push_google is not None:
                push_google(args.url, state)
            save_state(state_path, state)
            print(summary)
            return 0
        print(f"Watching {watch} every {args.interval:g}s. "
              f"Ctrl+C to stop.")
        try:
            while True:
                summary = one_cycle(client, args.workspace, watch,
                                    library, state, move=args.move)
                if summary != "Nothing new to file.":
                    print(summary)
                if push_google is not None:
                    push_google(args.url, state)
                save_state(state_path, state)
                time.sleep(args.interval)
        except KeyboardInterrupt:
            save_state(state_path, state)
            print("Stopped.")
            return 0


if __name__ == "__main__":
    sys.exit(main())
