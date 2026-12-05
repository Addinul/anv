# ANV Area B — Library, Layouts, Pinpoints, Citation Graph, Research Brief, Viewer, Golden Set

Part of the ANV workspace (spec: `docs/superpowers/specs/2026-12-05-anv-design.md`).
Owner: one team member on their own ILMUcode seat. Read the spec sections below before writing code.
**§14 (lawyer's real samples) overrides §8.3 wherever they differ** — the rules here follow §14.

- **Contract:** judgments uploaded in bulk are read, summarised and split into passages **with
  layout awareness** (§14.1–14.2), never with approval cards; smart search takes a BM or English
  research question and returns a **research brief organised by legal proposition** above the case
  list (§14.4, §16.5, §16.7), with pinpoints, the generic "Supports your position" / "Against
  your position" columns, landmark and "not in your library" sections, and can never invent a
  case, citation or quote; **search matches tags first (instant), then content** (§16.3); the file
  card shows "Authority for", cites and cited-by before the PDF is opened (§16.4); "Show me" opens
  the judgment at the cited passage, highlighted.
- **Files it owns:** `anv/library/` (bulk judgment ingest, normalisation, layout handling,
  passage splitting, sections, FTS5 + embedding index, hybrid search, rerank, research brief,
  citation graph, similar-names), the file-card and "Show me" viewer pages under `web/`, and tests
  under `tests/area_b/` (fixtures: recorded ILMU responses, made-up sample documents — §13.2 layout).
- **Wave 1 (§16.6 — his asks, live 6 Dec):** PDF Inbox → reader → tags + tag views → file cards
  with "Authority for", cites/cited-by → search with "where it lives" → research brief by
  proposition with Supports/Against columns + copy outline → Show me → demo workspace. Wave 2
  (§16.6): .docx submission outline export; landmark / most recent / not-in-library in the UI.

## Reading the two layouts (§14.1)

- Samples are LexisNexis PDF exports with a text layer — no OCR needed.
- **Page 1 is a LexisNexis cover sheet: skip it; never index or show it.**
- Strip running headers ("Page 2 of 6", case name) and footers before splitting.
- Normalise text first: replacement characters (`` → quote), soft hyphens, broken words across
  lines.
- Reported (MLJ): no paragraph numbers; pinpoint is the law-report page from star markers
  `[*382]`…`[*389]`; extra sections (Case Summary, BM summary, Notes, Cases referred to,
  Legislation referred to, counsel) precede the judgment.
- Unreported (MLJU): paragraphs `[1]`, `[2]`… at line start, **often with no space after `]`**
  ("[1]Pemohon…"); pinpoint is the paragraph ("at [17]"); header then judgment only.
- The three samples (private workspace only — copyrighted, never in demo, repo or video):
  *Soo Shiok Liong v PP* [1993] 2 MLJ 381, *Tengku Adnan v PP* [2019] MLJU 658, *Eu Chai Huat lwn
  PP* [2021] MLJU 979.

## Passages and sections (§14.2, replaces the §8.3 split rule)

- Numbered paragraphs: `(?m)^\s*\[(\d{1,4})\]\s*` (space after `]` optional). **Only inside the
  judgment body** — headnote "(1) (2) (3)" lists are not paragraph numbers.
- No numbered paragraphs (older reported cases): chunk the judgment body by blank lines into
  80–300-word passages.
- Every passage stores: `section` (`headnote` | `held` | `bm_summary` | `cases_referred` |
  `judgment`), `para_no` (or null), `report_page` (from the last `[*NNN]` seen, or null), `pdf_page`.
- **Pinpoint shown to the user:** reported → "[1993] 2 MLJ 381 at 387"; unreported → "[2019] MLJU
  658 at [17]". The `pdf_page` is used only to open "Show me" at the right place.
- Quotes from `headnote`/`held`/`bm_summary` are labelled **"Headnote (publisher's summary)"** —
  lawyers cite the judge's words, not the publisher's. Search ranks `judgment` passages above
  headnote passages when both match.

## Search pipeline (§8.3 steps 1–7, as modified by §14)

1. `ilmu-mini-v3.3` rewrites the query into a short English + BM version plus key terms.
2. FTS5 BM25 top 50 over original + both rewrites; `ilmu-embedding-v1` vector top 50 for both
   rewrites (vectors as float32 blobs in SQLite, cosine similarity in `numpy`).
3. Merge with reciprocal rank fusion; rerank with `bge-reranker` to top 10; group by judgment (max
   3 passages per case).
4. Best rerank score below threshold (start 0.3, tune on the golden set) → "Nothing in your library
   matches. Closest: …" shown as not a match.
5. `ilmu-glm-5.3-flash` writes one "why relevant" line per case using **only** the given passages,
   citing passage pinpoints.
6. **Verify:** every quoted span must be found verbatim in the stored passage (after whitespace
   normalisation) — failing lines are dropped. Case names, citations, dates and counts always come
   from the database, never from model text.
7. Similar names: other judgments scoring ≥ 85 with `rapidfuzz` on case names shown under "Similar
   name, different point" with their `issues[0]`.

## Citation graph (§14.3)

- Parse "Cases referred to" (name, citation, treatment: refd/folld/not-folld) and in-text
  citations (`\[\d{4}\]\s*\d*\s*(MLJU?|CLJ|AMR|MLRA|MLRH|CLJ Rep)\s*\d+` plus party names) into
  `citations(from_document_id, cited_name, cited_citation, treatment, matched_document_id)`.
- **Landmark** = cited most often by other judgments *in his library* (in the samples:
  *Soo Shiok Liong* cited by both later cases; *Zulkifflee bin Hj Hassan v PP* by all three).
- **"Cited but not in your library"**: listed so he can download them from his subscription
  (e.g. *Manickam & Ors v PP* (1982) CLJ Rep 552, cited 4× in *Eu Chai Huat*). ANV never searches
  outside his files — it shows exactly what to fetch next.

## Search by what's inside, see where it lives (§16.3)

- "Find me files related to bail" matches **tags first (instant)**, then content (FTS5 +
  embeddings, §8.3).
- Each result shows: file name, case name and citation, **its tags (= where it lives)**, and the
  matching snippet with pinpoint.

## File card (§16.4 — click a result before opening the PDF)

- Shows: case name + citation · court · decision date; tags as **buttons that open that tag's
  view** (the "folder"), not the file; summary; **"Authority for"** — the legal propositions this
  case can be cited for, each with a pinpoint and checked against the text (§14.4 rules);
  **Cites / Cited by (in your library)** from the citation graph; `[Open PDF]` and
  `[Add to research]` actions.

## Research brief as a submission foundation (§16.5 + §16.7 — bail is the test case, not the product)

ANV is for his daily work across **any area of law** (criminal, civil, family, land…). Bail is only
the first topic we verify with, because that's what he sent. **Nothing in code, prompts, tags or UI
may be bail-specific** — topic tags come from whatever catchwords and text each judgment has.

- Organised by **legal proposition**, each backed by authorities across his files ("connecting the
  dots"): Principle lines with Established/Applied authorities, then the two-column split. **The
  columns are generic: "Supports your position" / "Against your position".** The model picks labels
  that fit the question when obvious (bail or sentencing → "Mitigate" / "Aggravate"; civil → "For
  the plaintiff" / "For the defendant"), otherwise the generic pair. **He can flip which side is
  "his"** (a switch on the brief).
- Each point is a proposition + authorities + pinpoint + short verified quote.
- Built from the retrieved passages only (top ~20 after rerank); **`ilmu-glm-5.3`** (not flash —
  hardest reasoning task) writes it in his language, every sentence carrying one or more passage
  IDs. One brief ≈ one LLM call over ~20 passages; budget ≈ 15K tokens on plan quota.
- A sentence whose passage IDs are not in the retrieved set is dropped. Shown quotes are checked
  verbatim (§8.3 step 7). Case names, citations, dates and counts come from the database.
- "Landmark", "Most recent" and "Not in your library" are computed from the database (citation
  graph, decision dates), never written by the model.
- Each source chip opens "Show me" at that passage.
- **Submission outline export (promoted to Wave 2):** copy and `.docx`. Format: heading per
  proposition, the point in one sentence, then each authority as "*Case name* [citation] at
  pinpoint: 'quote'".
- **Golden set (§16.7):** starts with the bail entries (§14.5) and must grow to **at least two
  other topics** as he sends more cases.

## Tests that prove it works (spec §9 + §14.5)

All with the fake ILMU client unless marked live.

- Layouts: cover sheet skipped and never indexed; running headers/footers stripped; `[1]Pemohon`
  (no space) is a paragraph marker; headnote "(1) (2) (3)" lists are not; reported-case passages
  carry `report_page` from `[*NNN]`; passages carry `section`/`para_no`/`pdf_page`.
- Pinpoints: reported shows "[1993] 2 MLJ 381 at 387"; unreported shows "[2019] MLJU 658 at [17]";
  "Show me" opens at the right `pdf_page`, cited passage highlighted.
- Ranking: `judgment` passages rank above `headnote` passages when both match; headnote quotes are
  labelled "Headnote (publisher's summary)".
- Search **never returns a case not in the library**; quote verification drops altered quotes; BM
  query finds English passages and vice versa; empty-library and no-match answers.
- Citation graph: "Cases referred to" and in-text citations parsed into `citations`; landmark
  computed as most-cited in his library; "not in your library" lists cited-but-unmatched cases.
- Research brief: built only from retrieved passage IDs (a sentence with unknown IDs is dropped);
  organised by legal proposition; **columns are "Supports your position" / "Against your
  position"** with labels adapted to the question and a flip switch for his side;
  Landmark/Most recent/Not-in-library values match the database; quote verification drops altered
  quotes; each point carries pinpoint + verified quote.
- **No topic-specific wording (§16.7):** a test scans every prompt and template the area ships and
  fails if any contains topic-specific wording (e.g. "bail", "mitigat", "aggravat", "accused",
  "offence", "plaintiff" — except in the golden-set fixture data, where real questions may mention
  any topic). Topics must come from data, not code.
- **Golden set coverage (§16.7):** at least three topics before submission (bail + two others as
  he sends more cases).
- Tag-first search (§16.3): a tag match returns instantly without any AI call; results show tags
  and snippet with pinpoint; a content search also runs when tags don't match.
- File card (§16.4): tags are buttons opening the tag view; "Authority for" propositions are
  checked against the text; Cites/Cited by come from the citation graph.
- Submission outline (§16.5): export format has a heading per proposition, one-sentence point,
  authorities as "*Case name* [citation] at pinpoint: 'quote'".
- **Golden set (§14.5, first entries — more as he sends cases):**

| Question | Must appear in top results |
|---|---|
| Factors for setting quantum of bail | Soo Shiok Liong (factors at 387–388) |
| Landmark case on quantum of bail | Soo Shiok Liong (cited by 2) |
| Prinsip jaminan tidak boleh menghukum (BM query) | Soo Shiok Liong and Eu Chai Huat |
| Can the court drop the passport-surrender condition? | Tengku Adnan |
| Current practice on quantum of bail | Eu Chai Huat (most recent) |
