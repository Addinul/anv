"""Law-area roll-up (Wave 2): map topic tags to top-level folders.

The folder list is DATA — law_areas.json at the repo root (never under
anv/ or web/, so tests/base/test_no_topic_wording.py keeps passing) — a
list of {"folder": name, "match": [roots/keywords, ...]} entries.

Matching is case-insensitive on the topic tag's root name (first segment
of the topic path) and its child names. A root that matches nothing
becomes its own top-level folder under its own cleaned name, so new
areas of law still appear; never "Other".

The file is loaded once and cached (path overridable via the
ANV_LAW_AREAS environment variable).
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent  # repo root

_MAX_LEN = 80
_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _clean_name(name: str) -> str:
    """Windows-safe folder name: strip unsafe chars, collapse spaces."""
    text = unicodedata.normalize("NFKC", str(name or ""))
    text = _UNSAFE.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip().strip(". ")
    return text[:_MAX_LEN] or "Misc"


def _load(path: str | Path | None = None) -> dict[str, str]:
    """keyword (lowercase) -> folder name, from law_areas.json."""
    source = Path(path) if path else \
        Path(os.environ.get("ANV_LAW_AREAS", ROOT / "law_areas.json"))
    mapping: dict[str, str] = {}
    try:
        entries = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return mapping
    for entry in entries if isinstance(entries, list) else []:
        folder = _clean_name(entry.get("folder", ""))
        for keyword in entry.get("match", []) or []:
            key = str(keyword).strip().lower()
            if key and folder:
                # first entry for a keyword wins
                mapping.setdefault(key, folder)
    return mapping


_CACHE: dict[str, str] | None = None


def _areas() -> dict[str, str]:
    global _CACHE
    if _CACHE is None:
        _CACHE = _load()
    return _CACHE


def reset_cache() -> None:
    """Tests: forget the cached map (ANV_LAW_AREAS may have changed)."""
    global _CACHE
    _CACHE = None


def law_area_for(topic_root: str, child_names: list[str] | None = None) -> str:
    """The top-level folder for a topic path: the first keyword (from the
    root's own name, then the child names, case-insensitive whole-name
    matches) that law_areas.json knows; otherwise the root's own cleaned
    name becomes its own folder — never "Other"."""
    areas = _areas()
    candidates = [topic_root, *(child_names or [])]
    for name in candidates:
        key = str(name or "").strip().lower()
        if key in areas:
            return areas[key]
    return _clean_name(topic_root)
