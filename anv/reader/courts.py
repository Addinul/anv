"""Canonical court names (R19): one tag per court level, place as child.

'High Court of Malaya at Butterworth' and 'MAHKAMAH TINGGI MALAYA
TEMERLOH' are both High Court tags with place children, so the library
groups judgments by court level across languages.
"""

from __future__ import annotations

import re

# level phrases (matched case-insensitively, longest first so
# 'court of appeal' wins over 'court')
_LEVELS: list[tuple[str, str]] = [
    ("Federal Court", r"federal\s+court|mahkamah\s+persekutuan"),
    ("Court of Appeal", r"court\s+of\s+appeal|mahkamah\s+rayuan"),
    ("High Court", r"high\s+court|mahkamah\s+tinggi"),
    ("Sessions Court", r"sessions?\s+court|mahkamah\s+se[sy]{1,2}yen|"
                        r"\bsyeen\b"),
    ("Magistrates' Court", r"magistrate'?s?\s+court|mahkamah\s+majistret"),
    # Malaysia's top court until 1994 (older reported judgments)
    ("Supreme Court", r"supreme\s+court|mahkamah\s+agung"),
]

# the same place under two names
_PLACE_ALIASES = {"pulau pinang": "Penang"}

# a bracket that describes the court's jurisdiction, not its place
_NOT_A_PLACE = re.compile(r"jurisdiction|appellate|original|bidang|kuasa|"
                          r"rayuan|division|bahagian|\bsc\b", re.IGNORECASE)

_PLACE_NOISE = re.compile(
    r"\bof\b|\bin\b|\bmalaya\b|\bmalaysia\b|\bsabah\b|\bsarawak\b|"
    r"\band\b|\bat\b|\bdi\b|\bcourt\b|\bmahkamah\b|"
    r"\bsessyen\b|\bsesyen\b|\bsyeen\b|\bmajistret\b|"
    r"\bmagistrate'?s?\b|\bhigh\b|\btinggi\b|\bfederal\b|\bpersekutuan\b|"
    r"\bappeal\b|\brayuan\b|\(sc\)", re.IGNORECASE)


def canonical_court(name: str) -> tuple[str, str | None] | None:
    """(level, place) for a court name, or None when not a court.

    Level: one of Federal Court / Court of Appeal / High Court /
    Sessions Court / Magistrates' Court (EN or BM phrases).
    Place: the text after ' at ', ' di ' or a comma; otherwise the words
    left after removing the level phrase and noise words; Title-cased;
    None when nothing is left.
    """
    if not name or not name.strip():
        return None
    text = name.strip()
    lowered = text.lower()

    level = None
    matched_span = None
    for level_name, pattern in _LEVELS:
        m = re.search(pattern, lowered)
        if m:
            level = level_name
            matched_span = m.span()
            break
    if level is None:
        return None

    # place: only text AFTER the level phrase (headers start "IN THE …" /
    # "DALAM …", which are never a place); a parenthetical such as
    # "(APPELLATE JURISDICTION)" — closed or cut off — is dropped, but a
    # bracketed place ("HIGH COURT (KUALA LUMPUR)", LexisNexis) is kept
    after_level = text[matched_span[1]:]
    bracket = re.search(r"\(([^)]*)\)?", after_level)
    tail = re.sub(r"\(.*$", "", after_level).strip()
    place = None
    if bracket and not _NOT_A_PLACE.search(bracket.group(1)):
        inner = bracket.group(1).strip()
        if inner and not _PLACE_NOISE.sub("", inner).strip() == "":
            place = inner
    for sep_pattern in (r"\s+at\s+", r"\s+di\s+", r","):
        if place is not None:
            break
        m = re.search(sep_pattern, " " + tail, re.IGNORECASE)
        if m:
            after = (" " + tail)[m.end():].strip()
            if after:
                place = after
                break
    if place is None:
        words = [w for w in tail.split() if not _PLACE_NOISE.search(w)]
        if words:
            place = " ".join(words)
    if place is not None:
        place = _PLACE_NOISE.sub("", place).strip(" ,-(").strip(")")
        # title-case per word but keep natural runs like 'Johor Bahru'
        place = " ".join(w.capitalize() for w in place.split())
        place = re.sub(r"\s+", " ", place).strip()
        place = _PLACE_ALIASES.get(place.lower(), place)
        if not place:
            place = None
    return (level, place)
