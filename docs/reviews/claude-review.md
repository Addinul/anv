# Claude review queue (overnight build, 6–7 Dec 2026)

Claude reviews every push to `main` about every 40 minutes and writes findings here. **ILMUcode never edits
this file.** ILMUcode reads it (after `git pull --rebase`) before starting each new phase and between
large steps, fixes every item marked **OPEN**, and names the item in the commit message
(e.g. `Review fix R3: mask spaced IC numbers`). Claude marks it **DONE** on the next check after
verifying the fix.

Severity: **BLOCKER** = fix before any new feature work; **MAJOR** = fix before the phase is called
done; **MINOR** = fix when convenient.

Last reviewed commit: `748797e` (Phase 3b + Phase 4)

## Tick log
- 01:2x — 4 new commits (Phase 2a–2c + tag-prompt fix); 151/151 tests green on HEAD; no nudge (working).
  Real-IC leak found (R2). Reader/golden scripts not committed yet, so no real-file run this tick.
- 01:55 — 4 new commits (2d, R2 fix, Phase 2 log, 3a); 167/167 green on HEAD; no nudge (working).
  Ran `scripts/reader_report.py` on both real folders: LexisNexis set mostly right (all 11 citations,
  courts and decision dates correct; export date never used); court-portal set weak → R4–R8.
  **Phase 2 is not done yet** — BUILD_LOG says "verified on real folders", but R4–R6 are MAJOR.
- 02:23 — 5 new commits (3b golden set, Phase 3 log, Phase 4 screens + demo seed + README, Phase 4 log);
  167/167 green on HEAD; no nudge (R5 work in progress in `anv/reader/core.py`). Web screens escape
  document text before inserting HTML (good). New R9, R10. **Phase 4 is not done** while R1, R4–R6, R9,
  R10 are open — please work through the open list before polishing anything else.

## Phase 1 — reviewed 6 Dec, 97/97 tests green

No open items. Setup, routers, set-S fixtures and AGENTS.md rules accepted.

## Open items

Fix order: R1, R4, R5, R6, R9, R10 (MAJOR), then R7, R8. No new features until these are done.

- **R9 — MAJOR — OPEN. The golden set never touches real retrieval.** `scripts/golden_set.py:30` always
  uses `FakeIlmuClient`, so "real Genuine 5/6" measures only the FTS path with fake vectors and no
  reranker — it says nothing about the search the lawyer will use. Done when (after R1): `golden_set.py
  --live` loads `.env`, embeds the folder with `ilmu-embedding-v1`, runs the §14.5 questions through the
  real hybrid search + `bge-reranker` (BM question through the real rewrite model), prints per question the
  top-5 case names and pass/fail, and the cost from `ai_calls`. Run it on "Case Files Genuine" and record
  the score in BUILD_LOG. Keep the fake mode for CI.

- **R10 — MAJOR — OPEN. Demo seed uses folder names as topic tags.** `scripts/seed_demo.py:79-85` (offline
  mode) turns the folder name into a topic tag. Our folders are `bail`, `criminal-other`, `distractors`,
  `scanned-ocr-only`, `civil-procedure`, `defamation` — judges would see tags like "distractors" and
  "scanned-ocr-only", and the demo wouldn't show ANV's real tagging (§15.1, §16.7: topics come from the
  documents). Done when: the demo is seeded only through the real pipeline (catchwords + AI tags +
  embeddings, i.e. `--live`), folder names never become tags, scanned files land as `needs_ocr` (R8), and
  the offline mode is either removed or used only for tests with synthetic files.

- **R4 — MAJOR — OPEN. Case name and court are wrong on most court-portal files.** In the reader report on
  "Case Files Public" (22 text-layer files), the case name is a sentence fragment or a cited case in ~15
  (P1, P3, P4, P5, P6, P7, P9, P11, P12, P14, P16, P17, P18, P20, P21–P26 — e.g. P21–P23 all come out as a
  case they cite; P25 "PENDAKWA RAYA v S"), and court is "-" in ~18. In "Case Files Genuine",
  *Kompleks Perkayuan* gets a sentence as its name and *Malayan United Finance* gets a cited case's name.
  For P18 the stored case name even includes the party's IC number. File cards, search results and the demo
  will show these. Done when: (a) portal header parsing reads the parties between `ANTARA`/`BETWEEN` and
  `LAWAN`/`AND` (multi-party, "& Ors"), court from the header's first lines (`DALAM MAHKAMAH …`,
  `IN THE HIGH COURT …`, `MAHKAMAH RAYUAN`, `FEDERAL COURT`); LexisNexis name from the title block, never
  from "Cases referred to"; (b) when the rules give a low-confidence name (no " v "/" lwn ", > 120 chars,
  lowercase sentence words, matches a cited case), the §18 AI fallback (ilmu-mini, IDs masked, via the
  wrapper) extracts case name, court and date, and its answer must appear in the document text; (c) ID
  numbers are stripped from stored case names; (d) a test on a fixture per layout; (e) the reader report
  shows a correct name and court for ≥ 20 of the 22 public text files and all 11 genuine files.

- **R5 — MAJOR — OPEN. Paragraphs are too coarse for pinpoints.** `[n]` paragraphs are not detected in
  reported MLJ files that have them: Ng Chia Wei (paragraphs only) → 5 passages, 0 numbered; Jamboi and
  Kompleks Perkayuan (star pages *and* paragraphs) → 0 numbered. Star-page-only judgments are split into
  ~12 passages for a whole judgment (Soo Shiok Liong, Bandar Builder, Raja Zainal Abidin), so "Show me" and
  verified quotes can't land on the right spot. Portal files P12, P14, P17, P18, P24, P4 collapse to 1–5
  passages (numbered `1.` style and/or footer splicing). Done when: `[n]` with or without a following space
  is found in all MLJ variants; star-page judgments split at paragraph breaks (blank line / indented first
  line) into roughly 40–150 passages, each tagged with its star page; portal `1.`/`[1]` styles split; every
  text-layer file in both folders has ≥ 10 passages; a fixture test for each case.

- **R6 — MAJOR — OPEN. Catchword tags are cut at line wraps.** Tags come out as line fragments, e.g. one
  tag "Civil Procedure - Res judicata - Cause of action estoppel - Two similar causes of action between
  similar" and the next "parties in two different proceedings - …". Done when: wrapped catchword lines are
  joined first; each catchword is split on ` - ` / ` – ` / ` — ` into a topic path (level 1 "Civil
  Procedure", level 2 "Res judicata", level 3 "Cause of action estoppel") stored as parent/child topic
  tags; long descriptive tails (the "Whether …" questions) are not tags; test with the s01/s03 fixtures.

- **R7 — MINOR — OPEN.** Citations list the document itself first (e.g. each genuine file's own name
  appears as its first "citation", with treatment None). Exclude citations that match the document's own
  citation or case name. Court strings lose the closing bracket ("SUPREME COURT (KUALA LUMPUR"). Bandar
  Builder's case name includes its citation.

- **R8 — MINOR — OPEN.** P8 (Goh Leong Yong) decision date not found; the five scanned files return 0–1
  passage — fine (OCR is an extra), but they should get status `needs_ocr` and a clear message in the
  Inbox, not look processed.

- **R1 — MAJOR — OPEN (still).** Nothing loads `.env` yet (no loader in `anv/`, `scripts/`,
  requirements). Without it `scripts/golden_set.py` and local runs have no ILMU key. Done when: a small
  loader (python-dotenv pinned, or a 10-line parser) runs for local scripts and the app, **never overrides
  variables already set** (Azure app settings win), never prints the key, and is skipped in tests. Run the
  golden set with it.

## Done

- **R2 — BLOCKER — DONE (`2f39aae`).** The real NRIC from the masking examples is gone from HEAD
  (`git grep` finds nothing); fixtures use a fictional number. It remains in older commits — the user
  decides whether to rewrite history.
- **R3 — MINOR — DONE.** `deploy.yml` has `concurrency: group: deploy-azure`. Keep running the full suite
  before every push.
