# R4/R6 helper functions appended to anv/reader/core.py.
# Written as a separate import module to keep core.py clean.

from __future__ import annotations

import re


def looks_like_case_name(name: str | None) -> bool:
    """R4: a case name has ' v ' / ' lwn ' / ' lawan ' or short
    party-like words — not a sentence fragment or long clause."""
    if not name:
        return False
    if len(name) > 120:
        return False
    if re.search(r"\s(?:v|lwn|lawan|versus)\s", name, re.IGNORECASE):
        return True
    words = name.split()
    if len(words) <= 8 and all(w[:1].isupper() or w.isnumeric()
                               for w in words):
        return True
    return False


def cover_party_line(text: str) -> str | None:
    """R4: the LexisNexis cover's own party line ('1. X lwn Y dan
    lain-lain,' before 'Client/Matter:') when the citation match picks a
    cited case instead. IC/passport text is stripped. Only meaningful
    for LexisNexis exports (a cover sheet present)."""
    if not re.search(r"Client/Matter|Job No|LexisNexis", text[:800],
                     re.IGNORECASE):
        return None          # portal files have no cover sheet
    m = re.search(r"^\s*\d+\.\s+(.+?)\s*$\nClient/Matter",
                  text, re.MULTILINE)
    if m:
        name = _clean_party(m.group(1))
        if looks_like_case_name(name):
            return name
    # fallback: the first line containing lwn/lawan/v with party-like
    # words, within the COVER region only (the first ~8 lines: body text
    # cites other cases that would otherwise win, R4)
    head = text[:600]
    for line in head.splitlines():
        line = line.strip()
        m2 = re.match(r"^\d+\.\s+(.+?)(?:,\s*)?$", line)
        candidate = m2.group(1) if m2 else line
        if re.search(r"\s(?:lwn|lawan)\s", candidate) or \
                re.search(r"\sv\.?\s", candidate):
            name = _clean_party(candidate)
            if looks_like_case_name(name):
                return name
    return None


def _clean_party(raw: str) -> str:
    name = re.sub(r"\(\s*No\.?\s*K/P\s*:?.*?\)", "", raw)
    name = re.sub(r"\(\s*NO\.?\s*KP\s*:?.*?\)", "", name, flags=re.IGNORECASE)
    name = re.sub(r"\(\s*(?:PASSPORT|IC|I/C|No\.)[^)]*\)", "", name,
                  flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", name).strip().rstrip(",")


def portal_case_name(text: str) -> str | None:
    """R4: court-portal header parties — BETWEEN/ANTARA blocks with role
    suffixes and numbered parties (to AND/DAN or LAWAN); standalone
    LAWAN; same-line 'X LAWAN Y'; parties before AND; press summaries.
    IC/passport lines stripped from names."""
    # strip e-filing footers FIRST: they splice into party lines
    # (R12a: P14's respondent was a timestamp)
    from anv.reader.core import EFILING_FOOTER_RE
    text = EFILING_FOOTER_RE.sub(" ", text)
    lines = [ln.strip() for ln in text.splitlines()]

    def first_party(side_lines: list) -> str | None:
        out = []
        for ln in side_lines:
            ln = ln.strip()
            if not ln:
                continue
            ln = re.sub(r"^\d+\.\s*", "", ln)
            if ln.startswith("(") or ln.startswith("["):
                continue
            if re.match(r"^(DALAM|IN THE|PERBICARAAN|RAYUAN|KES|COURT|"
                        r"MAHKAMAH|ANTARA|BETWEEN|NO\.|In the|Arrest|"
                        r"APPEAL|PERMOHONAN|SEMUDAH|ALASAN|GROUNDS|"
                        r"Ringkasan|Summary|Section|Act)", ln, re.I):
                continue
            if re.fullmatch(r"\d{1,3}", ln):
                continue          # page-number line
            cleaned = _clean_party(re.split(r"…|\.\.\.", ln)[0])
            if cleaned:
                out.append(cleaned)
        return out[0] if out else None

    # case-number lines: 'PERBICARAAN JENAYAH NO.: X', 'KES JENAYAH: X',
    # 'PERBICARAAN JENAYAH: BL-…' (colon form without NO), appeal headers
    # NO: W-…' — a header word followed by a case number (R4)
    case_no_pat = re.compile(
        r"^(PERBICARAAN|RAYUAN|PERMOHONAN|SEMUDAH|KES|"
        r"APPEAL|REVISION|APPLICATION)[^\n]{0,30}(:|NO)", re.I)
    case_no_pat2 = re.compile(
        r"^[A-Z][A-Za-z ]{3,40}(NO\.?\s*[:.]?\s*[A-Z0-9-]|:\s*[A-Z]{1,4}-)")
    case_no_pat3 = re.compile(
        r"^[A-Z]{2,}\s+NO\.?\s*[:.]?\s*[A-Z0-9-]")


    # merge two-line markers: 'DI' + 'ANTARA' → 'DI ANTARA'
    merged = []
    for i, ln in enumerate(lines):
        if ln.upper() == "DI" and i + 1 < len(lines) and \
                lines[i + 1].upper().startswith("ANTARA"):
            merged.append("DI ANTARA")
        elif ln.upper().startswith("ANTARA") and i > 0 and \
                lines[i - 1].upper() == "DI":
            continue
        else:
            merged.append(ln)
    lines = merged

    for i, ln in enumerate(lines):
        if not (case_no_pat.match(ln) or case_no_pat2.match(ln) or
                case_no_pat3.match(ln)):
            continue
        window = lines[i + 1:i + 30]
        # BETWEEN/ANTARA → AND/DAN or LAWAN
        for j, w in enumerate(window):
            if w.upper() in ("BETWEEN", "ANTARA", "DI ANTARA"):
                after = window[j + 1:]
                for k, w2 in enumerate(after):
                    if w2.upper() in ("AND", "DAN", "LAWAN", "LWN"):
                        left = first_party(after[:k])
                        right = first_party(after[k + 1:])
                        if left and right:
                            return f"{left} v {right}"
                break
        # standalone LAWAN / LWN: the applicant sits between the case
        # number and LAWAN (P14 shape), else above the number
        for j, w in enumerate(window):
            if w.upper() in ("LAWAN", "LWN"):
                left = first_party(window[:j]) or                     first_party(lines[max(0, i - 4):i])
                right = first_party(window[j + 1:])
                if left and right:
                    return f"{left} v {right}"
        # same-line 'X LAWAN Y'
        for w in window:
            m = re.match(r"^(.+?)\s+LAWAN\s+(.+?)\s*$", w)
            if m:
                left = _clean_party(m.group(1))
                right = _clean_party(m.group(2))
                if left and right:
                    return f"{left} v {right}"
        # parties after the number, then AND/DAN
        for j, w in enumerate(window):
            if w.upper() in ("AND", "DAN"):
                left = first_party(window[:j])
                right = first_party(window[j + 1:])
                if left and right:
                    return f"{left} v {right}"
        # P14 shape: party lines directly ABOVE the case number, then
        # LAWAN below it — the applicant comes before the number
        for j, w in enumerate(window):
            if w.upper() in ("LAWAN", "LWN"):
                above = first_party(lines[max(0, i - 3):i])
                below = first_party(window[j + 1:])
                if above and below:
                    return f"{above} v {below}"
                break
        # no party block found after this case number — try the next
        # case-number line (a second header deeper in the file) and the
        # summary form; don't break the outer scan here

    m = re.search(r"^\s*(?:Summary of|Ringkasan)\s+(.+?)\s*$",
                  text, re.IGNORECASE | re.MULTILINE)
    if m and re.search(r"\s(?:v\.|versus|lwn|lawan)\s",
                       m.group(1), re.IGNORECASE):
        # drop the leading 'Summary of' words (R12b)
        name = m.group(1)
        name = re.sub(r"^\s*(?:Summary of|Ringkasan)\s+", "", name,
                      flags=re.IGNORECASE)
        return _clean_party(name)
    return None


def strip_sentence_prefix(name: str) -> str:
    """R12d: cited-case names sometimes carry the sentence before them
    ('Thus in the case of X v Y', 'Adalah wajar Mahkamah meneliti: X lwn
    Y') — keep only the parties: the segment after the last sentence
    break, then drop leading connector words up to the first
    capitalised party token."""
    if " v " not in name and " lwn " not in name and " lawan " not in name:
        return name
    parts = re.split(r"[.:]\s+", name)
    best = parts[-1].strip()
    for part in parts:
        if re.search(r"\s(?:v\.|lwn|lawan)\s", part):
            best = part.strip()
            break
    # drop leading connector prose: 'Thus in the case of', 'in', 'kes',
    # 'the case of' … up to the first token that starts a party name
    tokens = best.split()
    while tokens:
        first = tokens[0]
        if re.match(r"^(thus|in|the|case|of|kes|dalam|bahawa|bahawa|"
                    r"ia|ini|dan|atau|sebagaimana|jika|oleh|untuk|"
                    r"tersebut|berikut|berdasarkan|sejak|sebelum)$",
                    first, re.I):
            tokens.pop(0)
            continue
        break
    return " ".join(tokens) if tokens else best


def portal_court(text: str) -> str | None:
    """R4: the court from the first header lines — 'DALAM MAHKAMAH …' /
    'IN THE … COURT' (portal), falling back to MLJ standalone lines."""
    for line in text.splitlines()[:60]:
        ln = line.strip()
        m = re.match(
            r"^((?:DALAM\s+)?MAHKAMAH[^\n]{3,60}"
            r"|IN THE [A-Z ,'()]{3,60}COURT[A-Z ,()']{0,30}"
            r"|FEDERAL COURT[^\n]{0,40}"
            r"|(?:SUPREME|HIGH|SESSIONS|MAGISTRATE'?S) COURT[^\n]{0,40})",
            ln)
        if m:
            return re.sub(r"\s+", " ", m.group(1)).strip(" |,-")
    return None


def catchwords_after_summary(text: str) -> list:
    """R6: catchword lines after 'Case Summary' (real MLJ), wrapped lines
    joined, split on spaced dashes (em/en/hyphen), descriptive tails
    ('Whether…' questions, comma phrases, > 60 chars) dropped."""
    m = re.search(r"^\s*Case Summary\s*:?\s*$",
                  text, re.IGNORECASE | re.MULTILINE)
    if not m:
        return []
    raw_lines = []
    for line in text[m.end():m.end() + 800].splitlines():
        line = line.strip()
        if not line:
            continue
        if len(raw_lines) >= 1 and re.match(
                r"^(A |The |An |On |In \d|At |\(|\d)", line):
            break
        if re.match(r"^(Held|Case Analysis)", line, re.I):
            break
        raw_lines.append(line)
    if not raw_lines:
        return []
    joined = " ".join(raw_lines)
    joined = re.sub(r"\s*[-\u2014\u2013]\s*", " - ", joined)
    segments = [s.strip() for s in re.split(r"\s-\s", joined) if s.strip()]
    topics = []
    for seg in segments:
        if len(seg) > 60 or "," in seg:
            continue
        # question/holding tails are not topics (R6 minor): EN 'whether…'
        # and BM 'sama ada…' forms; holding descriptions
        if re.search(r"\b(whether|when|what|which|how)\b", seg, re.I):
            continue
        if re.search(r"\b(sama ada|sepatutnya|terhalang|dibenarkan|"
                     r"dipertimbangkan|diberikan)\b", seg, re.I):
            continue
        if re.search(r"\b(given|granted|refused|allowed|dismissed|"
                     r"considered|applicable|ought)\b", seg, re.I):
            continue
        topics.append(seg)
    seen = set()
    out = []
    for t in topics:
        key = t.lower()
        if key not in seen:
            seen.add(key)
            out.append(t)
    return out[:6]
