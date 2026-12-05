# Claude review queue (overnight build, 6–7 Dec 2026)

Claude reviews every push to `main` about every 40 minutes and writes findings here. **ILMUcode never edits
this file.** ILMUcode reads it (after `git pull --rebase`) before starting each new phase and between
large steps, fixes every item marked **OPEN**, and names the item in the commit message
(e.g. `Review fix R3: mask spaced IC numbers`). Claude marks it **DONE** on the next check after
verifying the fix.

Severity: **BLOCKER** = fix before any new feature work; **MAJOR** = fix before the phase is called
done; **MINOR** = fix when convenient.

Last reviewed commit: `1e08f8c` (Phase 2a–2c)

## Tick log
- 01:2x — 4 new commits (Phase 2a–2c + tag-prompt fix); 151/151 tests green on HEAD; no nudge (working).
  Real-IC leak found (R2). Reader/golden scripts not committed yet, so no real-file run this tick.

## Phase 1 — reviewed 6 Dec, 97/97 tests green

No open items. Setup, routers, set-S fixtures and AGENTS.md rules accepted.

## Open items

- **R3 — MINOR — OPEN.** Two deploy failures overnight (both already recovered — later deploys are green):
  (a) 17:03Z: Azure `Conflict (409)` — two pushes 18 s apart started overlapping OneDeploys. Done when
  `.github/workflows/deploy.yml` has `concurrency: { group: deploy-azure, cancel-in-progress: false }` so
  deploys queue instead of colliding. (b) 17:15Z: `f819a8a` was pushed with a failing test
  (`test_no_topic_wording`: "bail", "criminal" in `anv/reader/pipeline.py`); CI stopped the deploy and
  `1e08f8c` fixed it. Reminder: run the **full** suite before every push, not only the area's tests.

- **R2 — BLOCKER — OPEN.** The NRIC used as the strict/spaced masking example (the one at the lines listed
  below) is a **real person's** number — it is printed in public judgment P20. Don't repeat it anywhere,
  including commit messages. It came from Claude's own spec example (now removed from §18 — Claude's mistake) and was
  copied into: `AGENTS.md:38`, `anv/reader/core.py:89-90`, `tests/area_a/test_reader_core.py:190,193`,
  `tests/base/test_fixtures.py:119,121`, `tests/fixtures/make_fixtures.py:334` and the generated
  `tests/fixtures/s06_court_portal_footer.pdf`. Done when: every occurrence is replaced with a fictional
  number such as `991231-99-0001` / `991231 – 99 – 0001` (state code 99 doesn't exist), s06 is regenerated,
  tests still green, and `git grep` for that number (strict or spaced) returns nothing. (The other two IC-like numbers in the fixtures,
  811225-… and 870916-…, were checked against all 41 real PDFs and are fictional — fine.) Do not rewrite git
  history; the user decides that.

- **R1 — MAJOR — OPEN.** The local `.env` now holds a working `ILMU_API_KEY` (checked: `GET /v1/models`
  returns 200), but nothing loads it: `anv/config.py` says ".env is loaded by the runner", and no runner does.
  So `scripts/reader_report.py`, `scripts/golden_set.py` and local `uvicorn` runs would see no key and fall
  back or fail. Done when: a small loader (python-dotenv pinned in requirements, or a 10-line parser) runs at
  startup for local scripts and the app, **never overrides variables already set** (Azure app settings win),
  never prints the key, and is skipped in tests (tests keep the fake client). Use it for the real-file
  reader and golden-set runs.
