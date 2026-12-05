"""Reader report: run the reader over a folder of judgment PDFs.

Usage:
    .venv/Scripts/python scripts/reader_report.py [FOLDER]

Defaults to the synthetic fixtures. Set ANV_SAMPLES_DIR to a real folder
("Case Files Genuine" or "Case Files Public") — those files are git-ignored
and never committed; the report prints structure only (layout, counts,
fields), never the document text.

Prints per file: layout, case name, citation, court, decision date,
paragraphs, star pages, tags, citations found.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from anv.reader.core import read_pdf  # noqa: E402


def report(folder: Path) -> int:
    seen: set[Path] = set()
    pdfs = []
    for pattern in ("*.pdf", "*.PDF"):
        for p in folder.rglob(pattern):
            key = str(p.resolve()).lower()
            if key not in seen:
                seen.add(key)
                pdfs.append(p)
    pdfs.sort(key=lambda p: str(p).lower())
    if not pdfs:
        print(f"no PDFs under {folder}")
        return 1
    print(f"== {folder} ({len(pdfs)} files) ==")
    problems = 0
    for pdf in pdfs:
        try:
            r = read_pdf(pdf)
        except Exception as exc:
            print(f"  ERROR {pdf.name}: {exc}")
            problems += 1
            continue
        stars = sorted({p.report_page for p in r.passages if p.report_page})
        paras = [p for p in r.passages if p.para_no]
        tags = r.catchwords
        cites = r.citations_in_text
        flag = ""
        if not r.passages:
            flag += " [NO PASSAGES]"
            problems += 1
        if r.suspicious_instructions:
            flag += " [FLAGGED]"
        print(f"  {pdf.name}")
        print(f"    layout: {r.layout}{flag}")
        print(f"    case:   {r.case_name or '-'}")
        print(f"    cit:    {r.citation or '-'}")
        print(f"    court:  {r.court or '-'}")
        print(f"    date:   {r.decision_date or '-'}"
              f" ({'cover skipped' if r.cover_sheet_skipped else 'no cover'})")
        print(f"    paras:  {len(r.passages)} passages,"
              f" {len(paras)} numbered, lang={r.language}")
        print(f"    stars:  {stars[:8]}")
        print(f"    tags:   {tags or '-'}")
        print(f"    cites:  {len(cites)}"
              + (f" e.g. {cites[0]['cited_name'][:40]}"
                 f" ({cites[0].get('treatment')})" if cites else ""))
        if r.warnings:
            print(f"    warn:   {r.warnings}")
        if not r.decision_date:
            problems += 1
    print(f"\n{len(pdfs) - problems}/{len(pdfs)} files read cleanly"
          f" ({problems} problem(s))")
    return 0 if problems == 0 else 2


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else \
        ROOT / "tests" / "fixtures"
    folder = folder if folder.is_absolute() else ROOT / folder
    sys.exit(report(folder))
