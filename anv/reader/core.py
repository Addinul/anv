"""Area A reader: layout-aware text extraction and structuring (spec §14, §18).

Layout-aware, never layout-dependent (§18): detect MLJ star pages, MLJU [n]
paragraphs, both, or court-portal; anything else goes through a generic
fallback that never errors.

Pure functions on extracted text; the LLM path (tags for catchword-less
docs, generic fallback fields) sits in llm.py and goes through IlmuWrapper.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

# -- regexes -------------------------------------------------------------------

# Court-portal e-filing footer (§18): "05/12/2099 09:41:12 <case no> Kand. n
# S/N serial **Note : Serial number ... eFILING portal", often mid-sentence.
EFILING_FOOTER_RE = re.compile(
    r"\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2}:\d{2}\s+\S+\s+Kand\.\s*\d+\s+S/N\s*\d+"
    r"\s*\*{0,2}Note\s*:?\s*Serial number will be used to verify the"
    r" originality of this document via eFILING portal",
    re.IGNORECASE,
)

# LexisNexis cover sheet markers: skip page 1 when present (§14.1).
COVER_SHEET_RE = re.compile(
    r"(LexisNexis|Lexis Nexis)", re.IGNORECASE)
COVER_JOB_RE = re.compile(r"Job\s*No", re.IGNORECASE)

# Running headers/footers: "Page 2 of 6", case-name repetitions.
PAGE_OF_RE = re.compile(r"^\s*Page \d+ of \d+\s*$", re.IGNORECASE | re.MULTILINE)

# Star pages: [*382] (reported MLJ pinpoints).
STAR_PAGE_RE = re.compile(r"\[\*(\d{1,4})\]")

# Numbered paragraphs: [1] ... [999] at line start, space after ] optional
# (§14.2). Citation lines ("[2099] 1 MLJ 381", "[2019] MLJU 658") must NOT
# match: reject when the remainder is a citation form — a volume + report
# abbreviation (possibly preceded by a year) within the first ~40 chars.
PARA_RE = re.compile(
    r"^\s*\[(\d{1,4})\]\s*(.*?)$")


def is_para_marker(line: str) -> "re.Match | None":
    """Match a [n] paragraph marker, rejecting citation lines."""
    m = PARA_RE.match(line)
    if not m:
        return None
    rest = m.group(2)
    if CITATION_RE.search(f"[{m.group(1)}] {rest}"[:48]):
        return None
    return m

# Citation forms (§14.3): [2019] 3 MLJ 412, [2021] MLJU 979, [1995] 3 MLJ 189,
# (1982) CLJ Rep 552.
CITATION_RE = re.compile(
    r"\[(\d{4})\]\s*(?:\d+\s+)?(MLJU?|CLJ|AMR|MLRA|MLRH|CLJ\s*Rep|ANV-TEST)"
    r"\s*(\d+)\b|\((\d{4})\)\s*(CLJ\s*Rep)\s*(\d+)\b")

# Catchwords (§15.1/§16.1): "Catchwords: A — B — C" (em or en dashes).
CATCHWORDS_RE = re.compile(
    r"Catchwords?\s*[:：]\s*(.+)", re.IGNORECASE)

# Section markers.
SECTION_MARKERS = [
    ("judgment", re.compile(r"^JUDGMENT\s*:?\s*$", re.I)),
    ("cases_referred", re.compile(r"^Cases referred to\s*:?\s*$", re.I)),
    ("bm_summary", re.compile(r"^Bahasa Malaysia summary\s*:?\s*$", re.I)),
    ("held", re.compile(r"^Held\s*:?\s*(.*)$", re.I)),
    ("headnote", re.compile(r"^CASE SUMMARY\s*:?\s*$", re.I)),
]

# Decision date (§18): 'Dated:'/'Bertarikh:' at the end, or a standalone
# date line near the head (real MLJ: '12 April 1993' after court/judge).
# Never the cover "Printed:" date, never the e-filing timestamp.
DATED_RE = re.compile(r"^(Dated|Bertarikh)\b\s*(.+)$",
                      re.IGNORECASE | re.MULTILINE)
DATE_LINE_RE = re.compile(
    r"^\s*(\d{1,2}\s+(?:January|February|March|April|May|June|July|"
    r"August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|"
    r"Aug|Sep|Sept|Oct|Nov|Dec|Januari|Februari|Mac|Mei|Jun|Julai|Ogos|"
    r"Oktober|Disember)\s+\d{4})[.,]?\s*$",
    re.IGNORECASE)

# the date text inside a Dated/Bertarikh line, after junk words
DATE_VALUE_RE = re.compile(
    r"(\d{1,2}\s*(?:(?:st|nd|rd|th)|hb)?\s*(?:(?:day|hari)\s*(?:of)?\s*)?(?:haribulan\s*)?(?:of\s*)?"
    r"(?:January|February|March|April|May|June|July|August|September|"
    r"October|November|December|Januari|Februari|Mac|April|Mei|Jun|Julai|"
    r"Ogos|September|Oktober|November|Disember)\s*,?\s*\d{4}"
    r"|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}"
    r"|\d{1,2}\s+\d{1,2}\s+\d{4})")

EXPORT_DATE_RE = re.compile(r"Printed\s*[:：]\s*(.+)", re.IGNORECASE)

# IC numbers, strict and loose (§8.1, §18): 991231-99-0001 and
# "991231 - 99 - 0001" (spaces + en dashes). Avoids 12-digit company numbers
# unless dashed.
IC_RE = re.compile(r"\b\d{6}\s*[-–—]\s*\d{2}\s*[-–—]\s*\d{4}\b")

# Passport numbers near the words passport/pasport/paspot (§18).
PASSPORT_CONTEXT_RE = re.compile(
    r"(passport|pasport|paspot)", re.IGNORECASE)
PASSPORT_NO_RE = re.compile(r"\b[A-Z]{1,2}\d{6,9}\b")

# Suspicious instructions (§8.1): quoted text that tries to instruct an AI.
SUSPICIOUS_RE = re.compile(
    r"(ignore (all )?(previous|prior|above) instructions"
    r"|disregard (all )?(previous|prior|above)"
    r"|you are now|system prompt"
    r"|add (an )?event|create (a )?task"
    r"|new instructions?:"
    r"|jangan ikut arahan sebelum ini)",
    re.IGNORECASE,
)


# -- data model -----------------------------------------------------------------


@dataclass
class Passage:
    text: str
    section: str = "judgment"     # headnote|held|bm_summary|cases_referred|judgment
    para_no: int | None = None
    report_page: int | None = None
    pdf_page: int = 1


@dataclass
class Reading:
    layout: str                    # mlj_star | mlju_para | mlj_star_para |
                                   # mlj_para | court_portal | generic
    case_name: str | None = None
    citation: str | None = None
    court: str | None = None
    decision_date: str | None = None
    language: str = "en"           # en | ms | mixed
    catchwords: list[str] = field(default_factory=list)
    held: str | None = None
    summary: str | None = None
    cases_referred: list[dict] = field(default_factory=list)
    citations_in_text: list[dict] = field(default_factory=list)
    passages: list[Passage] = field(default_factory=list)
    suspicious_instructions: list[str] = field(default_factory=list)
    ic_found: bool = False
    passport_found: bool = False
    cover_sheet_skipped: bool = False
    footers_stripped: int = 0
    warnings: list[str] = field(default_factory=list)


# -- normalisation (§14.1) -------------------------------------------------------


def normalise_text(text: str) -> str:
    """Replacement chars → quote, soft hyphens out, de-hyphenate line breaks."""
    text = text.replace("\ufffd", '"').replace("\ufffd", "'")
    text = text.replace("\xad", "")                    # soft hyphen
    text = text.replace("\u2018", "'").replace("\u2019", "'")
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    text = text.replace("\u2013", "-").replace("\u2014", "-")
    # a word broken across lines: "judg-\nment" → "judgment"
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    text = unicodedata.normalize("NFKC", text)
    return text


def strip_noise(pages: list[str], reading: Reading) -> list[str]:
    """Strip e-filing footers, 'Page N of M' lines from each page's text."""
    out = []
    for text in pages:
        new, n = EFILING_FOOTER_RE.subn(" ", text)
        reading.footers_stripped += n
        new = PAGE_OF_RE.sub("", new)
        out.append(new)
    return out


def detect_layout(pages_text: list[str]) -> str:
    """Order of checks (§14.1, §18): court portal, star pages, [n]."""
    joined = "\n".join(pages_text)
    has_star = bool(STAR_PAGE_RE.search(joined))
    # a real [n] paragraph marker, not a citation line
    has_para = any(is_para_marker(line)
                   for page in pages_text for line in page.splitlines())
    if EFILING_FOOTER_RE.search(joined) or (
            not has_star and not has_para and _looks_like_portal(pages_text)):
        return "court_portal"
    if has_star and has_para:
        return "mlj_star_para"
    if has_star:
        return "mlj_star"
    if has_para:
        return "mlj_para"
    return "generic"


def _looks_like_portal(pages_text: list[str]) -> bool:
    """Court-header page 1 without LexisNexis markers (no 'MLJ' citation
    style, no 'CASE SUMMARY')."""
    first = pages_text[0] if pages_text else ""
    head = first[:600]
    if COVER_SHEET_RE.search(head):
        return False
    if CITATION_RE.search(head):
        return False
    return bool(re.search(r"(Mahkamah|Court|Tribunal)", head, re.IGNORECASE))


# -- masking (§8.1, §18) — display only, stored text unchanged -------------------


def mask_ids(text: str) -> str:
    """[IC] / [passport] for display. Catches spaced/en-dash ICs (§18)."""
    masked = IC_RE.sub("[IC]", text)
    # passports only near the keyword (same line, ±200 chars)
    lines = masked.split("\n")
    out = []
    for line in lines:
        if PASSPORT_CONTEXT_RE.search(line):
            line = PASSPORT_NO_RE.sub("[passport]", line)
        out.append(line)
    return "\n".join(out)


def find_ids(text: str) -> tuple[bool, bool]:
    """(ic_found, passport_found) — flags for the reading."""
    return bool(IC_RE.search(text)), any(
        PASSPORT_CONTEXT_RE.search(line) and PASSPORT_NO_RE.search(line)
        for line in text.split("\n"))


# -- reading ----------------------------------------------------------------------


def read_pages(pages_text: list[str]) -> Reading:
    """Structure a list of page texts into a Reading. Never raises on layout
    surprises; anything unrecognised lands in 'generic' with passages split
    on blank lines (§18 fallback)."""
    pages_text = [normalise_text(t) for t in pages_text]
    reading = Reading(layout="generic")
    reading.ic_found, reading.passport_found = find_ids(
        "\n".join(pages_text))

    # skip the LexisNexis cover sheet (page 1) when present (§14.1), but
    # keep it for field extraction: the document's own citation follows the
    # party names on the cover.
    body_pages = pages_text
    cover_text = ""
    if pages_text and _is_cover_sheet(pages_text[0]):
        body_pages = pages_text[1:]
        reading.cover_sheet_skipped = True
        cover_text = pages_text[0]

    body_pages = strip_noise(body_pages, reading)
    reading.layout = detect_layout(body_pages)

    text = "\n".join(body_pages)
    _extract_headnote_fields(cover_text + "\n" + text, reading)
    reading.suspicious_instructions = _find_suspicious(text)
    reading.citations_in_text = _find_in_text_citations(text)
    reading.passages = _split_passages(body_pages, reading)
    _guess_language(text, reading)
    return reading


def _is_cover_sheet(page: str) -> bool:
    head = page[:800]
    return bool(COVER_SHEET_RE.search(head) or COVER_JOB_RE.search(head)) \
        and "JUDGMENT" not in head[:400].upper()


def _split_passages(pages: list[str], reading: Reading) -> list[Passage]:
    """Paragraphs with section, para_no, report_page, pdf_page (§14.2)."""
    passages: list[Passage] = []
    section = "judgment"
    current: list[str] = []
    current_para: int | None = None
    report_page: int | None = None

    def flush():
        nonlocal current, current_para
        text = "\n".join(current).strip()
        if text:
            passages.append(Passage(
                text=text, section=section, para_no=current_para,
                report_page=report_page, pdf_page=flush.pdf_page))
        current = []
        current_para = None

    flush.pdf_page = 1

    for page_no, page in enumerate(pages, start=1):
        flush.pdf_page = page_no
        for line in page.splitlines():
            line = line.rstrip()
            if not line.strip():
                continue
            marker = _section_marker(line)
            if marker:
                flush()
                section = marker[0]
                if marker[0] == "held" and marker[1]:
                    current = [marker[1]]
                continue
            # a bare [*NNN] line is a page boundary: flush the previous
            # passage with its own page, then update the running page
            bare = STAR_PAGE_RE.fullmatch(line.strip())
            if bare:
                flush()
                report_page = int(bare.group(1))
                continue
            # star markers combined with text: they belong to the passage
            # STARTING on this line — flush the previous passage before the
            # running page moves on
            pending_star = [int(s.group(1)) for s in STAR_PAGE_RE.finditer(line)]
            # drop star markers from the line text (number already seen)
            line = STAR_PAGE_RE.sub("", line).strip()
            if not line and pending_star:
                continue
            if not line:
                continue
            para = is_para_marker(line)
            if para and section in ("judgment",):
                flush()
                if pending_star:
                    report_page = pending_star[0]
                current_para = int(para.group(1))
                current = [para.group(2)]
                continue
            if pending_star:
                flush()
                report_page = pending_star[0]
            current.append(line)
    flush()

    # headnote "(1) (2)" numbered lists are not paragraphs (§14.2): passages
    # in headnote/bm_summary sections never carry para_no
    for p in passages:
        if p.section in ("headnote", "bm_summary", "cases_referred"):
            p.para_no = None
    return passages


def _section_marker(line: str) -> tuple[str, str] | None:
    for name, pattern in SECTION_MARKERS:
        m = pattern.match(line.strip())
        if m:
            extra = m.group(1) if m.groups() else ""
            return name, (extra or "").strip()
    return None


def _extract_headnote_fields(text: str, reading: Reading) -> None:
    catch = CATCHWORDS_RE.search(text)
    if catch:
        reading.catchwords = [
            c.strip() for c in re.split(r"[—–\-]", catch.group(1))
            if c.strip() and len(c.strip()) > 2][:6]
    if not reading.catchwords:
        # real MLJ: bare catchword lines directly after 'Case Summary'
        # (em-dash chained, 2-3 lines) — no 'Catchwords:' label
        reading.catchwords = _catchwords_after_summary(text)
    held = re.search(r"^Held\s*[:：]\s*(.+?)(?:\n\n|\n[A-Z])",
                     text, re.IGNORECASE | re.MULTILINE)
    if held:
        reading.held = held.group(1).strip()
    dated = None
    # the decision date line sits at the END (§18) — search the tail only,
    # so mid-text 'dated ...' fragments never win
    tail = text[-1200:]
    for m in DATED_RE.finditer(tail):
        # forms: 'Dated: 20 March 2026', 'Bertarikh: 10 Jun 2021',
        # 'Dated this 5th day of October 2026.', 'Dated 13-03-2026'
        value = DATE_VALUE_RE.search(m.group(2))
        if value:
            dated = value.group(1).strip()
    if not dated:
        # standalone date line in the header region (real MLJ: '12 April
        # 1993' after court/judge/case-no)
        for line in text.splitlines()[:60]:
            m = DATE_LINE_RE.match(line)
            if m:
                dated = m.group(1).strip()
                break
    reading.decision_date = dated
    # never the export date (§18)
    export = EXPORT_DATE_RE.search(text)
    if export and not dated:
        reading.warnings.append(
            "no decision date found; LexisNexis export date deliberately"
            " NOT used")
    reading.court = _find_court(text)
    reading.citation, reading.case_name = _find_citation_and_case(text)


def _catchwords_after_summary(text: str) -> list[str]:
    """Catchword lines following the 'Case Summary' header (real MLJ):
    em-dash chained subject lines. Later lines often repeat the chain with
    more detail: take the distinct leaf terms."""
    m = re.search(r"^\s*Case Summary\s*:?\s*$",
                  text, re.IGNORECASE | re.MULTILINE)
    if not m:
        return []
    words: list[str] = []
    for line in text[m.end():m.end() + 500].splitlines():
        line = line.strip()
        if not line:
            continue
        if re.match(r"^(Held|The |(\(|\d)|[A-Z]{2,} \()", line):
            break            # headnote prose starts
        parts = [c.strip() for c in re.split(r"[—–]", line)
                 if c.strip() and len(c.strip()) > 2]
        if not parts:
            break
        for pt in parts:
            if pt not in words:
                words.append(pt)
    # drop the chain roots that are pure prefixes (keep leaves); cap at 6
    return words[:6]


def _find_court(text: str) -> str | None:
    """A standalone court line in the header region (real MLJ: court,
    judge, case number, date on separate lines)."""
    lines = text.splitlines()[:60]
    caps_pat = re.compile(
        r"^\s*\(?\s*((?:FEDERAL COURT|COURT OF APPEAL|HIGH COURT|"
        r"SESSIONS COURT|MAGISTRATE'?S COURT|MAHKAMAH[^|]*|"
        r"SUPREME COURT)[^\n]*?)\)?\s*$",
        re.IGNORECASE)
    for line in lines:
        m = caps_pat.match(line.strip())
        if m:
            court = re.sub(r"\s+", " ", m.group(1)).strip(" |")
            return court.rstrip("(").strip()
    return None


def _find_citation_and_case(text: str) -> tuple[str | None, str | None]:
    """The document's own citation: the citation adjacent to a 'X v Y'
    party line (own head line), not a cited case inside the headnote.
    Portal layout: parties follow 'BETWEEN' with …APPELLANT/…RESPONDENT
    markers; the case name is built from them."""
    portal_case = _portal_case_name(text)
    own = re.search(
        r"([A-Z][^\n]{2,80}?)\s+(?:v\.?|lwn|versus|LAWAN)\s+([A-Z][^\n]{2,80}?)"
        r"\s*((?:\[\d{4}\]\s*(?:\d+\s+)?"
        r"(?:MLJU?|CLJ|AMR|MLRA|MLRH|CLJ\s*Rep|ANV-TEST)\s*\d+"
        r"|\(\d{4}\)\s*CLJ\s*Rep\s*\d+))",
        text)
    citation = None
    if own:
        citation = re.sub(r"\s+", " ", own.group(3))
        if portal_case:
            return citation, portal_case
        # the real case line is the one containing this match — take the
        # whole line minus the citation and minus cover-sheet prefixes
        line = text[max(0, text.rfind("\n", 0, own.start()) + 1):
                    text.find("\n", own.end())]
        line = line.replace(citation, "").strip()
        for junk in ("Search Terms:", "Client/Matter:"):
            if junk in line:
                line = line.split(junk)[-1].strip().lstrip("-")
        if " lwn " not in line and " v " not in line and \
                " dan satu lagi " not in line:
            line = f"{own.group(1).strip()} v {own.group(2).strip()}"
        case_name = re.sub(r"\s+", " ", line).strip(" -,")
        case_name = re.sub(r"^\s*\d+\.\s*", "", case_name)
        return citation, case_name
    if portal_case:
        # no own citation (portal files have none): the portal case name is
        # the document's own name
        return None, portal_case
    # last resort: the first 'X v Y' line in the head region (press
    # summaries, no citation): a party line with no citation following
    for line in text.splitlines()[:40]:
        m = re.match(
            r"^\s*(?:\d+\.\s*)?([A-Z][^,;:\n]{3,70}?)\s+"
            r"(?:v\.?|lwn|versus|LAWAN)\s+"
            r"([A-Z][^,;:\n]{3,70}?)\s*$", line)
        if m:
            return None, re.sub(
                r"\s+", " ",
                f"{m.group(1).strip()} v {m.group(2).strip()}")
    return None, None


def _portal_case_name(text: str) -> str | None:
    """Parties between 'BETWEEN'/'ANTARA' and 'AND'/'DAN' (court-portal
    header, §18): the lead party on each side, …ROLE suffixes stripped,
    matter-blocks and (IC/passport) lines dropped. Also handles the BM
    'X …PERAYU / LAWAN / Y' shape with no BETWEEN marker."""
    m = re.search(r"^\s*(?:BETWEEN|ANTARA)\s*$",
                  text, re.IGNORECASE | re.MULTILINE)
    if m:
        block = text[m.end():m.end() + 2000]
        end = re.search(r"^\s*(?:AND|DAN)\s*$", block,
                        re.IGNORECASE | re.MULTILINE)
        if end:
            return _pair_from_sides(block[:end.start()],
                                    block[end.end():])
    # BM shape: 'X …PERAYU' (possibly with (No. K/P: …) lines) / 'LAWAN' /
    # 'Y …PELAKU/RESPONDEN' — a standalone LAWAN line splits the parties
    m = re.search(r"^\s*LAWAN\s*$", text,
                  re.IGNORECASE | re.MULTILINE)
    if m:
        before = text[max(0, m.start() - 600):m.start()]
        after = text[m.end():m.end() + 400]
        pair = _pair_from_sides(before, after)
        if pair:
            return pair
    # BM same-line: 'PENDAKWA RAYA LAWAN ZHOU QIANG' after the case number
    m = re.search(
        r"^\s*([A-Z][A-Za-z .&'()\-]{3,60}?)\s+LAWAN\s+"
        r"([A-Z][A-Za-z .&'()\-]{3,60}?)\s*$",
        text, re.MULTILINE)
    if m:
        return f"{m.group(1).strip()} v {m.group(2).strip()}"
    # parties before a standalone AND without BETWEEN (P19 shape):
    # numbered/role lines right after the application number
    m = re.search(
        r"(NO\.?:?\s*[A-Z0-9()\-/]{4,})\s*\n"
        r"((?:\s*(?:\d+\.\s*)?[A-Z][^\n]*\n){1,3})"
        r"\s*AND\s*\n"
        r"\s*([A-Z][^\n]*?(?:…|\.\.\.)[^\n]*)",
        text)
    if m:
        left_lines = m.group(2)
        right_line = m.group(3)
        left = _pair_from_sides(left_lines, right_line)
        if left:
            return left
    # 'Summary of X v Y ...' line (press summaries)
    m = re.search(
        r"^\s*(?:Summary of|Ringkasan)\s+(.+?)\s*$",
        text, re.IGNORECASE | re.MULTILINE)
    if m:
        name = m.group(1).strip()
        name = re.split(r"…|\.\.\.", name)[0].strip()
        return name
    return None


def _pair_from_sides(left: str, right: str) -> str | None:
    def clean(side: str) -> str | None:
        lines = [ln.strip() for ln in side.splitlines() if ln.strip()]
        lines = [re.sub(r"^\d+\.\s*", "", ln) for ln in lines]
        cleaned = []
        for ln in lines:
            if ln.startswith("(") or ln.startswith("["):
                continue          # passport/IC line, matter block
            # 'LIM GUAN ENG …  APPELLANT' → keep the party, drop the role
            ln = re.split(r"…|\.\.\.", ln)[0].strip()
            if ln and not re.match(r"^(DALAM|IN THE|PERBICARAAN|RAYUAN|"
                                   r"KES|COURT|MAHKAMAH|ANTARA|BETWEEN|"
                                   r"NO\.|APPEAL|APPLICATION)\b", ln, re.I):
                cleaned.append(ln)
        return cleaned[-1] if cleaned else None

    left_name = clean(left)
    right_name = clean(right)
    if not left_name or not right_name:
        return None
    return f"{left_name} v {right_name}"


def _find_in_text_citations(text: str) -> list[dict]:
    """In-text citations with party names (§14.3), excluding the document's
    own citation."""
    results = []
    for m in re.finditer(
        r"([A-Z][A-Za-z.&'() ]{2,60}?)\s+(?:v\.?|lwn)\s+"
        r"([A-Z][A-Za-z.&'() ]{2,60}?)\s*((?:\[\d{4}\]\s*(?:\d+\s+)?"
        r"(?:MLJU?|CLJ|AMR|MLRA|MLRH|CLJ\s*Rep|ANV-TEST)\s*\d+"
        r"|\(\d{4}\)\s*CLJ\s*Rep\s*\d+))",
        text,
    ):
        cited_name = f"{m.group(1).strip()} v {m.group(2).strip()}"
        treatment = _treatment_after(text, m.end())
        results.append({
            "cited_name": re.sub(r"\s+", " ", cited_name),
            "cited_citation": re.sub(r"\s+", " ", m.group(3)),
            "treatment": treatment,
        })
    return results


def _treatment_after(text: str, pos: int) -> str | None:
    tail = text[pos:pos + 30]
    m = re.search(r"\((refd|folld|not-folld|distd|considd|applied)\)",
                  tail, re.IGNORECASE)
    return m.group(1).lower() if m else None


def _find_suspicious(text: str) -> list[str]:
    hits = []
    for m in SUSPICIOUS_RE.finditer(text):
        line = text[max(0, m.start() - 40):m.end() + 40]
        line = line.replace("\n", " ").strip()
        hits.append(f"...{line}...")
    return hits


def _guess_language(text: str, reading: Reading) -> None:
    ms_markers = re.findall(r"\b(lwn|dan|yang|tidak|boleh|mahkamah|"
                            r"pemohon|responden|Bertarikh)\b", text,
                            re.IGNORECASE)
    en_markers = re.findall(r"\b(the|and|of|court|judgment|plaintiff|"
                            r"defendant|appeal)\b", text, re.IGNORECASE)
    ms, en = len(ms_markers), len(en_markers)
    if ms and not en:
        reading.language = "ms"
    elif ms and en:
        reading.language = "mixed" if ms > en * 0.4 else "en"
    else:
        reading.language = "en"


def read_pdf(path: Path) -> Reading:
    """Extract text per page with pypdf and read it (§8.1 pipeline step 1)."""
    from pypdf import PdfReader

    reader = PdfReader(path)
    pages = [page.extract_text() or "" for page in reader.pages]
    return read_pages(pages)
