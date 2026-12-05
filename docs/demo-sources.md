# ANV demo sources (set P, spec §18)

Every row was checked on 5 Dec 2026 by downloading the PDF and reading its text: the link works, the
case details below are taken from the document itself (not from the AI that suggested it), and the topic
was confirmed by counting the topic's key terms in the full text.

All are official copies published by the Malaysian judiciary (kehakiman.gov.my / e-KSS Sabah & Sarawak).
"Personal IDs" = the document prints NRIC/passport numbers; mask them on screen (§18) and never show them in
the video.

| # | Case (from the PDF) | Court | Case no. | Date | Kind | Pages | Text layer | Verified topic | Personal IDs | Use |
|---|---|---|---|---|---|---|---|---|---|---|
| P1 | Lim Guan Eng v Ruslan bin Kassim (minority) | Federal Court | 02(f)-61-07/2019(W) | 26 Feb 2021 | Summary of judgment | 27 | yes | Defamation (13 hits) | no | Demo: defamation |
| P2 | Lim Guan Eng v Ruslan bin Kassim (majority) | Federal Court | 02(f)-61-07/2019(W) | 26 Feb 2021 | Summary of judgment | 32 | **no (scanned)** | Defamation | ? | OCR test (extra); not in Wave 1 demo |
| P3 | Dato' Sri Dr Mohamad Salleh bin Ismail & National Feedlot Corporation Sdn Bhd v Mohd Rafizi bin Ramli | Federal Court | 02(f)-76-11/2020(W) | 21 Apr 2022 | Summary of judgment | 19 | yes | Defamation, fair comment (12) | **yes** | Demo: defamation |
| P4 | Mkini Dotcom Sdn Bhd & Ors v Raub Australian Gold Mining Sdn Bhd | Federal Court | 02(f)-61-08/2018(W) | 2 Jul 2021 | Judgment | 45 | yes | Defamation, responsible journalism (36) | no | Demo: defamation |
| P5 | Datuk Tee Guan Pian v David Wong & Anor | High Court, Kota Kinabalu | BKI-23NCvC-1/3-2022 | 29 Sep 2022 | Full judgment | 31 | yes | Defamation, malice, qualified privilege (45) | **yes** | Demo: defamation |
| P6 | Arab-Malaysian Credit Berhad v Nationwide Industries Sdn Bhd & 2 Ors | High Court, Kota Kinabalu | K22-36-1998 | 24 Sep 2021 | Full judgment | 21 | yes | Setting aside default judgment (25) | **yes** | Demo: civil procedure |
| P7 | Dato' Sri Mohd Najib bin Hj Abd Razak v Pendakwa Raya | Federal Court | 05(L)-289-12/2021(W) & related | 23 Aug 2022 | Grounds of judgment | 15 | yes | Criminal appeal; bail mentioned once | no | **Distractor** for bail searches |
| P8 | Goh Leong Yong v ASP Khairul Fairoz & 3 Ors | Federal Court | 05(HC)-158-11/2020(W) | 2021 | Summary of judgment | 37 | yes | Habeas corpus / preventive detention; bail peripheral (6) | no | Distractor / related |
| P9 | Maria Chin Abdullah v Ketua Pengarah Imigresen & Anor | Federal Court | 01(f)-5-03/2019(W) | 8 Jan 2021 | Summary of grounds | 18 | yes | Travel ban / passport; bail mentioned once | no | Distractor; related to passport conditions |
| P10 | Dato' Seri Mohd Najib bin Hj Abdul Razak v Pendakwa Raya | Court of Appeal | W-05-110-03/2019 | 7 May 2019 | Press summary | 5 | yes | Bias in opposing bail (5) | no | Weakly related to bail |

## Corrections to the AI's suggestions (why every row is checked)
- P6: the AI said "Sandakan, case name not indexed". The PDF is *Arab-Malaysian Credit Bhd v Nationwide
  Industries*, **Kota Kinabalu**, suit K22-36-1998, dated 24 Sep 2021.
- P8: the AI's file name says "Goh Yeong Yong"; the judgment says **Goh Leong Yong**.
- P4: listed as a "minority summary"; it is a 45-page judgment.
- P7, P9: listed under bail, but bail appears only once in each. They are not bail cases.

## Gaps still to fill (manual search on the e-judgment portal)
The lawyer's private set now covers bail, striking out and res judicata (spec §18), so the public demo should
mirror those topics:
- **Bail: 0 genuine public bail cases so far.** Need ~6 High Court / Sessions Court rulings on quantum of
  bail, bail conditions (passport surrender) or refusal.
- **Striking out: need ~4** (O. 18 r. 19 Rules of Court 2012; "striking out" + "plainly and obviously").
- Default judgment is no longer a priority (P6 stays as a distractor).

### Where to search
**https://ejudgment.kehakiman.gov.my/EJudgmentWeb/SearchPage.aspx?JurisdictionType=** — the judiciary's
public portal (about 33,900 judgments, free, no login). Note: the bare `ejudgment.kehakiman.gov.my` address
redirects to a court-staff login; use the full link above.

The search box ("Carian Umum") matches the **case number, parties and catchwords ("Kata Kunci")**, not the
full text. Catchwords are written like `CRIMINAL PROCEDURE: Bail – Quantum – ...`, so search single words that
appear in catchwords, then narrow with the filters:
- Bail: search `bail` (also try `jaminan`), set **Jenis Kes = Jenayah**, **Kategori Mahkamah = Mahkamah Tinggi**.
  Read each result's Kata Kunci; keep ones whose catchwords say *Bail – quantum*, *Bail – conditions*,
  *Bail – refusal* or *s. 388/389 Criminal Procedure Code*.
- Striking out: search `striking out`, **Jenis Kes = Sivil**; keep catchwords with *Striking out* /
  *O. 18 r. 19*.
- Download from the **Dokumen** column (PDF).

### Rules for each find
1. Open the PDF and check it really is about the topic (not one passing mention).
2. Add a row above with the details **read from the PDF**: case name, court, case no., date, pages.
3. Note if it prints IC or passport numbers.
4. Save the PDF in the team's shared folder (not the repo) as `P<n> - <short case name>.pdf`.
5. Tell seat 1 who found what, so two people don't download the same case.
