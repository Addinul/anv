"""No topic-specific wording in code (spec §16.7).

Bail is the test case, not the product: ANV serves any area of law. This test
fails if any prompt or template shipped in anv/ or web/ contains
topic-specific wording. Topics must come from data (catchwords, judgment
text), never from code.

Fixture data (tests/fixtures/, golden-set entries) may legitimately mention
any topic, so those directories are not scanned.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent

# Wording that reveals a hardcoded legal topic. Chosen to catch the bail
# test-case leaking into the product: stems so "bail/bailed/bailing",
# "mitigat(e/ion/ing)", "accused" etc. all match. "plaintiff"/"defendant"
# are allowed in role lists (reader party roles, §8.1), not in brief
# templates — role words are structural, not topical.
TOPIC_WORDS = [
    r"\bbail\w*", r"\bmitigat\w*", r"\baggravat\w*",
    r"\baccused\b", r"\boffence\b", r"\boffense\b",
    r"\bcriminal\b", r"\bsentencing\b", r"\bquantum\b",
    r"\bland\s+law\b", r"\bdivorce\b", r"\bfamily\s+law\b",
]
ALLOWED = {
    # structural terms that look topical but are reader-schema roles (§8.1)
    "defendant", "respondent", "appellant", "plaintiff",
}

SCANNED_DIRS = ["anv", "web"]
SKIP_PARTS = {"__pycache__", ".venv", "node_modules", "data"}
TOPIC_RE = re.compile("|".join(TOPIC_WORDS), re.IGNORECASE)


def iter_files():
    for top in SCANNED_DIRS:
        for path in (ROOT / top).rglob("*"):
            if not path.is_file():
                continue
            if any(part in SKIP_PARTS for part in path.parts):
                continue
            if path.suffix not in {".py", ".js", ".html", ".css", ".md", ".json"}:
                continue
            yield path


def topic_hits(text: str) -> list[str]:
    hits = []
    for match in TOPIC_RE.finditer(text):
        word = match.group(0).lower()
        if word in ALLOWED:
            continue
        hits.append(word)
    return hits


def test_no_topic_specific_wording_in_code():
    offenders = {}
    for path in iter_files():
        text = path.read_text(encoding="utf-8", errors="replace")
        hits = topic_hits(text)
        if hits:
            offenders[str(path.relative_to(ROOT))] = sorted(set(hits))
    assert not offenders, (
        "topic-specific wording found in code/prompts/templates (spec §16.7 — "
        "bail is the test case, not the product; topics come from data): "
        f"{offenders}"
    )
