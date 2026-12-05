"""Generate the synthetic fixture PDFs (spec §18, set S) into tests/fixtures/.

Run:  .venv/Scripts/python tests/fixtures/make_fixtures.py

Every file is FICTIONAL: first line "FICTIONAL TEST DOCUMENT", citations
[2099] ANV-TEST n, made-up parties, courts, dates and citations. The *layouts*
copy the real LexisNexis / court-portal shapes (§14.1, §18) so reader tests
exercise the same structures without real text. Never place these in the demo
workspace or show them as real.

Layout variants covered:
  s01 reported MLJ: star pages [*NNN], no [n] paragraphs (old style)
  s02 MLJU: [n] paragraphs, no space after "]" (BM body)
  s03 reported MLJ with BOTH star pages and [n] paragraphs (Jamboi style)
  s04 reported MLJ, paragraphs but no star pages (Ng Chia Wei style)
  s05 fully BM MLJU with BM summary
  s06 court-portal style: header, numbered paragraphs, e-filing footer on
      every page, loose IC numbers (spaces + en dashes), "Bertarikh" date

Cross-citations: s01 → s02 (folld), s02 → s01 (refd), s04 → s01 (folld),
s05 → s01 (refd) and s03 (folld), s06 → s05 (refd).
"""

from __future__ import annotations

from pathlib import Path

from pypdf import PdfWriter

FIXTURES_DIR = Path(__file__).resolve().parent

FIRST_LINE = "FICTIONAL TEST DOCUMENT"


def _write_pdf(path: Path, pages: list[list[str]]) -> None:
    """Write a one-font text PDF (simple content streams, latin-1)."""
    from pypdf.generic import (
        DecodedStreamObject,
        DictionaryObject,
        NameObject,
    )

    writer = PdfWriter()
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Courier"),
    })
    for lines in pages:
        page = writer.add_blank_page(width=595, height=842)
        page[NameObject("/Contents")] = \
            writer._add_object(_text_stream("\n".join(lines) + "\n"))
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({
                NameObject("/F1"): font,
            }),
        })
    with open(path, "wb") as fh:
        writer.write(fh)


def _text_stream(text: str):
    from pypdf.generic import DecodedStreamObject

    lines = text.split("\n")
    parts = ["BT", "/F1 9 Tf", "12 TL", "40 800 Td"]
    for line in lines:
        escaped = (
            line.replace("\\", r"\\")
            .replace("(", r"\(")
            .replace(")", r"\)")
        )
        parts.append(f"({escaped}) Tj")
        parts.append("T*")
    parts.append("ET")
    content = "\n".join(parts)
    stream = DecodedStreamObject()
    stream.set_data(content.encode("latin-1", "replace"))
    return stream


def _lexis_cover(case_name: str, citation: str) -> list[str]:
    return [
        FIRST_LINE,
        "LexisNexis Martindale-Bellis (M) Sdn Bhd",
        "",
        "Printed: 15 January 2023",
        f"Job No: 99{hash(case_name) % 1000:03d}",
        "Search terms: synthetic fixture",
        "",
        f"{case_name} {citation}",
    COVER_BREAK,
    ]


COVER_BREAK = "---COVER-BREAK---"


def _pages_from_lines(lines: list[str], per_page: int = 42) -> list[list[str]]:
    """Split lines into pages; a COVER_BREAK line ends page 1 (cover only)."""
    if COVER_BREAK in lines:
        idx = lines.index(COVER_BREAK)
        cover, rest = lines[:idx], lines[idx + 1:]
        return [cover] + [rest[i:i + per_page]
                          for i in range(0, len(rest), per_page)]
    return [lines[i:i + per_page]
            for i in range(0, len(lines), per_page)] or [[]]


def build_s01() -> list[str]:
    """Reported MLJ, star pages, no [n] paragraphs; cites s02."""
    lines = _lexis_cover("Fictional Pioneer Sdn Bhd v Fictional Trader Ltd",
                         "[2099] 1 ANV-TEST 381")
    lines += [
        "",
        "High Court, Fictional City",
        "",
        "Catchwords: Civil Procedure - Judgments - Setting aside - Fraud",
        "",
        "CASE SUMMARY",
        "(1) A judgment may be set aside where it was obtained by fraud.",
        "(2) The fraud must be proved on a balance of probabilities.",
        "",
        "Held: the court may impeach a judgment obtained by fraud, but the",
        "allegation must be distinctly pleaded and strictly proved.",
        "",
        "Bahasa Malaysia summary: Penghakiman boleh dibatalkan jika ia",
        "diperoleh melalui penipuan yang dibuktikan dengan jelas.",
        "",
        "Cases referred to:",
        "Fictional Trader Ltd v Fictional Pioneer Sdn Bhd [2099] ANV-TEST 979"
        " (folld)",
        "Fictional Anchor Bhd v Fictional Hull Sdn Bhd [2099] 2 ANV-TEST 12"
        " (refd)",
        "",
        "Fictional Q. Counsel and Fictional A. Counsel (Firm A) for the",
        "plaintiff; Fictional B. Counsel (Firm B) for the defendant.",
        "",
        "[2099] 1 ANV-TEST 381",
        "",
        "JUDGMENT",
        "",
        "[*382]",
        "This was an application to set aside a final judgment entered in",
        "default of appearance. The plaintiff company, a fictional vendor of",
        "synthetic goods, had obtained judgment after the defendant failed",
        "to acknowledge service.",
        "[*383]",
        "The defendant now asserted that the judgment was obtained by fraud.",
        "It pointed to a fabricated delivery note allegedly signed by its",
        "own officer, one number 870916-14-5521, whose signature the",
        "defendant said was forged.",
        "[*384]",
        "The governing principle is long settled. Fraud unravels everything.",
        "The court is not prepared to allow a judgment obtained by fraud to",
        "stand, but the party alleging fraud must prove it distinctly.",
        "[*387]",
        "Applying that standard, the delivery note in question was never",
        "authenticated. The officer whose signature appears on it denied",
        "making it, and the internal register contained no entry for the",
        "date shown.",
        "[*388]",
        "Accordingly the judgment is set aside. The counterclaim for",
        "fraudulent misrepresentation, however, was not proved to the",
        "required standard and is dismissed.",
        "",
        "Fictional Jaya B. Fictional JCA",
        "Dated: 20 Fictional 2099",
    ]
    return lines


def build_s02() -> list[str]:
    """MLJU, [n] paragraphs with no space after ']'; BM body; cites s01."""
    lines = [
        FIRST_LINE,
        "",
        "FICTIONAL COURT OF APPEAL, FICTIONAL PUTRA",
        "",
        "FICTITIOUS APEX SDN BHD lwn PENDAKWA FIKSI",
        "[2099] ANV-TEST 979",
        "",
        "Header (court, judge, case no, date, counsel)",
        "Fictional Azmi B. Fictional JCA",
        "Case No: F-99-1/2099",
        "",
        "JUDGMENT",
        "",
        "[1]Pemohon memohon agar penghakiman lalai yang diperoleh oleh",
        "responden dibatalkan atas alasan penipuan dalam penyata inventori.",
        "[2]Responden membantah bahawa alasan tersebut tidak dibuktikan",
        "dengan jelas seperti yang dikehendaki oleh Mahkamah Agung dalam",
        "Fictional Pioneer Sdn Bhd v Fictional Trader Ltd [2099] 1 ANV-TEST",
        "381 (refd).",
        "[3]Kes itu diiktiraf sebagai autoriti yang masih kukuh. Prinsip",
        "yang terkandung di situ terus digunakan oleh mahkamah.",
        "[11]Dalam keadaan ini, mahkamah mendapati penyata inventori telah",
        "difabrikasi. Penghakiman lalai dibatalkan.",
        "[17]Pemohon yang bekerjasama dengan pihak berkuasa dan menyerahkan",
        "pasportnya secara sukarela layak dipertimbangkan untuk pengurangan",
        "amaran kewangan.",
        "[20]Jaminan mesti mencukupi untuk memastikan kehadiran tertuduh",
        "tetapi tidak boleh bersifat menghukum.",
        "",
        "Bertarikh: 10 Fictional 2099",
    ]
    return lines


def build_s03() -> list[str]:
    """Reported MLJ with BOTH [*NNN] star pages and [n] paragraphs."""
    lines = _lexis_cover("Fictional Bank Bhd v Fictional Guarantor Sdn Bhd",
                         "[2099] 3 ANV-TEST 737")
    lines += [
        "",
        "High Court, Fictional City",
        "",
        "Catchwords: Banking - Guarantees - Fraud exception",
        "",
        "CASE SUMMARY",
        "(1) A surety may resist a guarantee claim where the bank's",
        "conduct amounts to fraud.",
        "",
        "Held: the fraud exception is narrow; a mere assertion of",
        "irregularity is insufficient.",
        "",
        "Cases referred to:",
        "Fictional Anchor Bhd v Fictional Hull Sdn Bhd [2099] 2 ANV-TEST 12",
        "(not-folld)",
        "",
        "JUDGMENT",
        "",
        "[2099] 3 ANV-TEST 737 at 739",
        "",
        "[1]The defendant executed a guarantee for the facilities of its",
        "holding company. It now resists summary judgment on the guarantee.",
        "[*739][2]The fraud exception to the enforceability of a guarantee",
        "is narrow. The surety must show the bank had actual knowledge of",
        "the fraud or was reckless as to it.",
        "[*740][3]On the facts, the alleged irregularities in the facility",
        "letters were never brought to the attention of the bank's",
        "officers, one of whom holds passport XA9988776.",
        "[*741][4]The claim succeeds. Judgment is entered for the plaintiff",
        "bank.",
        "",
        "Fictional Maria B. Fictional JC",
        "Dated: 3 Fictional 2099",
    ]
    return lines


def build_s04() -> list[str]:
    """Reported MLJ, [n] paragraphs but NO star pages; cites s01."""
    lines = _lexis_cover("Fictional Supplier Bhd v Fictional Buyer Sdn Bhd",
                         "[2099] 9 ANV-TEST 332")
    lines += [
        "",
        "High Court, Fictional City",
        "",
        "Catchwords: Civil Procedure — Setting aside — Fraud",
        "",
        "CASE SUMMARY",
        "(1) Second application to set aside a default judgment on fraud",
        "grounds after a first application failed.",
        "",
        "Held: fresh evidence of fraud justifies a second application.",
        "",
        "Cases referred to:",
        "Fictional Pioneer Sdn Bhd v Fictional Trader Ltd [2099] 1 ANV-TEST",
        "381 (folld)",
        "",
        "JUDGMENT",
        "",
        "[1]This is the second application by the defendant to set aside",
        "the default judgment entered against it in this fictional",
        "commercial dispute.",
        "[2]The first application failed for want of proof. The principle",
        "in Fictional Pioneer Sdn Bhd v Fictional Trader Ltd [2099] 1",
        "ANV-TEST 381 (folld) remains: fraud must be distinctly proved.",
        "[3]What distinguishes this application is the fresh evidence of",
        "the fabricated delivery notes, now verified by the fictional",
        "forensic examiner.",
        "[4]The judgment is set aside with costs.",
        "",
        "Fictional Lim B. Fictional JC",
        "Dated: 14 Fictional 2099",
    ]
    return lines


def build_s05() -> list[str]:
    """Fully BM reported MLJU with BM summary; cites s01 (refd), s03 (folld)."""
    lines = [
        FIRST_LINE,
        "",
        "FICTIONAL MAHKAMAH TINGGI, FIKSI",
        "",
        "KOMPLEKS FIKSI SDN BHD lwn PENERBIT FIKSI",
        "[2099] 6 ANV-TEST 635",
        "",
        "Fictional Hassan B. Fictional J",
        "",
        "JUDGMENT",
        "",
        "[1]Tuntutan ini berhubung dengan keputusan untuk menolak permohonan",
        "plaintif untuk menggugurkan nama defendan daripada writ.",
        "[2]Prinsip yang digariskan dalam Fictional Pioneer Sdn Bhd v",
        "Fictional Trader Ltd [2099] 1 ANV-TEST 381 (refd) diikuti di sini.",
        "[3]Amaun yang dituntutan adalah RM99,000 seperti dalam perjanjian",
        "fiksi yang ditandatangani oleh kedua-dua pihak.",
        "[9]Mahkamah mendapati permohonan plaintif tidak mempunyai asas",
        "yang kukuh dan oleh itu ditolak.",
        "[10]Rujukan juga dibuat kepada Fictional Bank Bhd v Fictional",
        "Guarantor Sdn Bhd [2099] 3 ANV-TEST 737 (folld) berhubung",
        "keperluan membuktikan penipuan dengan jelas.",
        "",
        "Bertarikh: 25 Fictional 2099",
    ]
    return lines


def build_s06() -> list[str]:
    """Court-portal style: header, numbered paragraphs, e-filing footer on
    every page, loose IC formats, Bertarikh at the end; cites s05."""
    body = [
        FIRST_LINE,
        "FICTIONAL SESSIONS COURT, FIKSI BUTTERWORTH",
        "",
        "Pendakwa Fiksi v Fictional Samad bin Fictional",
        "Case No: FA-99-77/2099",
        "",
        "GROUNDS OF JUDGMENT",
        "",
        "1.  The accused, IC 740602 - 08 - 5027, is charged with a fictional",
        "offence under section 99 of the Fictional Act 2099.",
        "2.  The accused applied for bail pending trial. The prosecution",
        "objects on the ground that the accused holds passport P9988776 and",
        "may abscond.",
        "3.  The passport was already surrendered to the court. The surety,",
        "IC number 811225-13-5533, is the accused's fictional employer.",
        "4.  In line with Kompleks Fiksi Sdn Bhd v Penerbit Fiksi [2099] 6",
        "ANV-TEST 635 (refd), the court considers cooperation with the",
        "authorities as a weighty factor.",
        "5.  Bail is fixed at RM9,000 with one surety. The passport remains",
        "with the court.",
        "",
        "Bertarikh: 7 Fictional 2099",
    ]
    footer = ("05/12/2099 09:41:12 FA-99-77/2099 Kand. 1 S/N 9991234"
              " **Note : Serial number will be used to verify the"
              " originality of this document via eFILING portal")
    # footer appears on every page, spliced mid-sentence on page 2+
    pages = _pages_from_lines(body, per_page=12)
    out: list[list[str]] = []
    for i, page in enumerate(pages):
        page = list(page)
        if i > 0:
            # splice mid-line like the real portal extractions do
            mid = len(page) // 2
            line = page[mid]
            page[mid] = f"{line[:len(line)//2]} {footer} {line[len(line)//2:]}"
        else:
            page.append(footer)
        out.append(page)
    return out  # already paginated


BUILDERS = {
    "s01_reported_mlj_star_pages.pdf": build_s01,
    "s02_mlju_paragraphs.pdf": build_s02,
    "s03_reported_mlj_star_and_paras.pdf": build_s03,
    "s04_reported_mlj_paras_no_star.pdf": build_s04,
    "s05_mlju_fully_bm.pdf": build_s05,
    "s06_court_portal_footer.pdf": build_s06,
}


def main() -> None:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    for name, builder in BUILDERS.items():
        result = builder()
        pages = result if isinstance(result[0], list) else \
            _pages_from_lines(result)
        _write_pdf(FIXTURES_DIR / name, pages)
        print(f"wrote {name} ({len(pages)} pages)")


if __name__ == "__main__":
    main()
