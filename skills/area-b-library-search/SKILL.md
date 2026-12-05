# ANV Area B — Library, Paragraphs, Hybrid Search, Viewer, Golden Set

Part of the ANV workspace (spec: `docs/superpowers/specs/2026-12-05-anv-design.md`).
Owner: one team member on their own ILMUcode seat. Read the spec sections below before writing code.

- **Contract:** judgments uploaded in bulk are read, summarised and split into paragraphs without
  approval cards (F5); smart search takes a BM or English query and returns ranked cases with
  quoted paragraphs (para numbers), a "why relevant" line per case, similar-name warnings, or
  "nothing in your library" — and can never invent a case, citation or quote (F6); "Show me" opens
  the judgment at the cited paragraph, highlighted.
- **Files it owns:** `library/` (bulk ingest of judgments, paragraph splitting, FTS5 + embedding
  index, hybrid search, rerank, grouping, verification, similar-names), the viewer page under
  `web/` for judgment reading and highlighting, and tests under `tests/area_b/` including the
  golden-set test.

## Search pipeline (spec §8.3)

1. Split paragraphs on numbered markers `^\s*\[?\(?\d{1,4}[\].)]\s`; if fewer than 10 found, split
   on blank lines into chunks of 120–400 words. Keep page numbers.
2. Index: FTS5 over paragraph text; `ilmu-embedding-v1` vector per paragraph (batch requests);
   vectors stored as float32 blobs, cosine similarity in `numpy`.
3. Query: `ilmu-mini-v3.3` rewrites the query into short English + BM versions plus key terms;
   FTS5 BM25 top 50 on original + both rewrites; vector top 50 on both rewrites; merge with
   reciprocal rank fusion; rerank with `bge-reranker` to top 10; group by judgment (max 3
   paragraphs per case).
4. Best rerank score below threshold (start 0.3, tune on the golden set) → "Nothing in your library
   matches. Closest: …" shown as not a match.
5. `ilmu-glm-5.3-flash` writes one "why relevant" line per case using **only** the given
   paragraphs, citing paragraph numbers.
6. **Verify:** every quoted span must be found verbatim in the stored paragraph (after whitespace
   normalisation) — failing lines are dropped. Case names and citations always come from the
   database, never from model text.
7. Similar names: other judgments scoring ≥ 85 with `rapidfuzz` on case names shown under
   "Similar name, different point" with their `issues[0]`.

## Tests that prove it works (spec §9)

All with the fake ILMU client unless marked live.

- Paragraph splitting: numbered-marker path and the blank-line fallback (≥ 10 markers rule,
  120–400-word chunks, page numbers kept).
- Search **never returns a case not in the library**; quote verification drops altered quotes;
  empty-library and no-match answers; BM query finds English paragraphs and vice versa.
- Similar-named cases are separated and shown with a different-point warning.
- "Show me" renders the judgment's paragraphs and scrolls to / highlights the cited ones.
- **Golden set:** 8–10 real questions from the lawyer with the cases he expects; a test checks each
  expected case appears in the top 5 (collected before threshold tuning).
