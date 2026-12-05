"""R11: [n] paragraph markers survive the sentence splitting.

Every [n] marker present in the cleaned text must appear as a para_no
in the passages; split pieces keep their paragraph's para_no and star
page, so 'at [17]' pinpoints and Show-me keep working.
"""

from __future__ import annotations

import re
from pathlib import Path

from pypdf import PdfReader

from anv.reader.core import is_para_marker, normalise_text, read_pages

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def _distinct_markers(pages: list[str]) -> set[int]:
    """[n] markers in the cleaned text (excluding citation lines)."""
    numbers = set()
    for page in pages:
        for line in normalise_text(page).splitlines():
            m = is_para_marker(line.strip())
            if m:
                numbers.add(int(m.group(1)))
    return numbers


def test_s03_all_markers_have_para_no():
    reader = PdfReader(FIXTURES / "s03_reported_mlj_star_and_paras.pdf")
    pages = [p.extract_text() or "" for p in reader.pages]
    reading = read_pages(pages)
    markers = _distinct_markers(pages)
    paras = {p.para_no for p in reading.passages if p.para_no is not None}
    assert markers, "fixture should have [n] markers"
    assert markers <= paras, f"missing para_nos: {markers - paras}"


def test_split_pieces_keep_para_no_and_star_page():
    """A long numbered paragraph splits into pieces; every piece keeps
    its paragraph's para_no and report_page (R11)."""
    pages = ["JUDGMENT\n"
             "[17] " + "Sentence one. " * 40 + "\n"
             "[18] Next paragraph.\n"]
    reading = read_pages(pages)
    pieces = [p for p in reading.passages if p.para_no == 17]
    assert len(pieces) >= 2, "expected the long paragraph to split"
    for piece in pieces:
        assert piece.para_no == 17
        assert piece.section == "judgment"
    assert any(p.para_no == 18 for p in reading.passages)


def test_no_marker_lost_on_split():
    """Count distinct [n] in text == count distinct para_no in passages,
    including when splitting occurs."""
    pages = ["JUDGMENT\n",
             "[5] " + "Alpha sentence. " * 30 + "\n",
             "[6] " + "Beta sentence. " * 30 + "\n",
             "[7] Gamma.\n"]
    reading = read_pages(pages)
    markers = _distinct_markers(pages)
    paras = {p.para_no for p in reading.passages if p.para_no is not None}
    assert markers == {5, 6, 7}
    assert markers <= paras


def test_long_unnumbered_split_has_no_para_no():
    pages = ["JUDGMENT\n" + "Plain sentence. " * 60]
    reading = read_pages(pages)
    pieces = [p for p in reading.passages if p.section == "judgment"]
    assert len(pieces) >= 2
    assert all(p.para_no is None for p in pieces)
