"""Wire the portal.py helpers into core.py (R4/R6).

Run after apply_review_fixes.py. Idempotent via the R46-WIRED marker.
"""

from __future__ import annotations

from pathlib import Path

CORE = Path(__file__).resolve().parent.parent / "anv" / "reader" / "core.py"


def main() -> None:
    src = CORE.read_text(encoding="utf-8")
    if "R46-WIRED" in src:
        print("already wired")
        return

    # import the helpers at module level
    old = "from anv.reader.core import" if False else None
    anchor = "from __future__ import annotations\n\nimport re\nimport unicodedata"
    new = (anchor +
           "\n\nfrom anv.reader.portal import (  # R46-WIRED\n"
           "    catchwords_after_summary as _catchwords_after_summary,\n"
           "    cover_party_line as _cover_party_line,\n"
           "    looks_like_case_name as _looks_like_case_name,\n"
           "    portal_case_name as _portal_case_name,\n"
           "    portal_court as _portal_court,\n"
           ")")
    assert anchor in src, "import anchor missing"
    src = src.replace(anchor, new, 1)

    # remove core's own _portal_case_name and _pair_from_sides (superseded)
    start = src.find("def _portal_case_name(text: str)")
    end = src.find("def _find_in_text_citations(")
    if start > 0 and end > start:
        src = src[:start] + src[end:]

    # remove core's own _catchwords_after_summary (superseded)
    start = src.find("def _catchwords_after_summary(text: str)")
    if start > 0:
        end = src.find("def _find_court(text: str)")
        if end > start:
            src = src[:start] + src[end:]

    # case-name fallbacks: use the confidence check + cover party line
    old = """    portal_case = _portal_case_name(text)"""
    new = """    portal_case = _portal_case_name(text)
    cover_party = _cover_party_line(text)"""
    assert old in src, "portal_case anchor missing"
    src = src.replace(old, new, 1)

    old = """    if own:
        citation = re.sub(r"\\s+", " ", own.group(3))
        if portal_case:
            return citation, portal_case"""
    new = """    if own:
        citation = re.sub(r"\\s+", " ", own.group(3))
        if portal_case and _looks_like_case_name(portal_case):
            return citation, portal_case
        if cover_party:
            return citation, cover_party"""
    if old in src:
        src = src.replace(old, new, 1)

    old = """    if portal_case:
        # no own citation (portal files have none): the portal case name is
        # the document's own name
        return None, portal_case"""
    new = """    if portal_case and _looks_like_case_name(portal_case):
        # no own citation (portal files have none): the portal case name is
        # the document's own name
        return None, portal_case
    if cover_party:
        return None, cover_party"""
    if old in src:
        src = src.replace(old, new, 1)

    # court: portal first-line form before the MLJ caps scan
    old = '''def _find_court(text: str) -> str | None:'''
    new = '''def _find_court(text: str) -> str | None:
    portal = _portal_court(text)
    if portal:
        return portal'''
    assert old in src, "court anchor missing"
    src = src.replace(old, new, 1)

    CORE.write_text(src, encoding="utf-8")
    print("wired R4/R6 helpers")


if __name__ == "__main__":
    main()
