"""Re-apply R4/R5/R6 fixes to anv/reader/core.py (restored from HEAD).

Run: .venv/Scripts/python scripts/apply_review_fixes.py
Idempotent: skips if the marker is already present.
"""

from __future__ import annotations

import re
from pathlib import Path

CORE = Path(__file__).resolve().parent.parent / "anv" / "reader" / "core.py"


def main() -> None:
    src = CORE.read_text(encoding="utf-8")
    if "R5-FIX" in src:
        print("already applied")
        return

    # ---- R5 fix 1: blank-line paragraph flush in the splitter ----------
    old = """            line = line.rstrip()
            if not line.strip():
                continue"""
    new = """            line = line.rstrip()
            if not line.strip():
                # blank line = paragraph break (R5-FIX): star-only
                # judgments split into real paragraphs, not ~12 blocks
                if current and section in ("judgment", "held"):
                    flush()
                continue"""
    assert old in src, "R5 blank-line anchor missing"
    src = src.replace(old, new, 1)

    # ---- R5 fix 2: [n] markers re-enter the judgment section ----------
    old = """            para = is_para_marker(line)
            if para and section in ("judgment",):
                flush()"""
    new = """            para = is_para_marker(line)
            if para:
                # a [n] paragraph after the headnote sections means the
                # judgment body has (re)started (R5-FIX)
                if section in ("headnote", "bm_summary", "cases_referred"):
                    section = "judgment"
                flush()"""
    assert old in src, "R5 para-section anchor missing"
    src = src.replace(old, new, 1)

    # ---- R5 fix 3: portal '1.' numbered + lettered sub-paragraphs -----
    old = """            para = is_para_marker(line)
            if para and section in ("judgment",):
                flush()
                if pending_star:
                    report_page = pending_star[0]
                current_para = int(para.group(1))
                current = [para.group(2)]
                continue
            current.append(line)"""
    if old in src:
        new = """            para = is_para_marker(line)
            if para:
                flush()
                if pending_star:
                    report_page = pending_star[0]
                current_para = int(para.group(1))
                current = [para.group(2)]
                continue
            # portal numbered paragraphs '1. Text' (R5-FIX)
            num = re.match(r"^(\\d{1,3})\\.\\s+(\\S.*)$", line)
            if num and section in ("judgment",) and \\
                    _is_body_text(num.group(2)):
                flush()
                current = [num.group(2)]
                continue
            # lettered sub-paragraphs '(a) Text' (R5-FIX)
            lettered = re.match(r"^\\(([a-z]{1,2})\\)\\s+(\\S.*)$", line)
            if lettered and _is_body_text(lettered.group(2)):
                flush()
                current = [lettered.group(2)]
                continue
            current.append(line)"""
        src = src.replace(old, new, 1)

    CORE.write_text(src, encoding="utf-8")
    print("applied R5 splitter fixes")


if __name__ == "__main__":
    main()
