# Claude review queue (overnight build, 6–7 Dec 2026)

Claude reviews every push to `main` about every 40 minutes and writes findings here. **ILMUcode never edits
this file.** ILMUcode reads it (after `git pull --rebase`) before starting each new phase and between
large steps, fixes every item marked **OPEN**, and names the item in the commit message
(e.g. `Review fix R3: mask spaced IC numbers`). Claude marks it **DONE** on the next check after
verifying the fix.

Severity: **BLOCKER** = fix before any new feature work; **MAJOR** = fix before the phase is called
done; **MINOR** = fix when convenient.

Last reviewed commit: `3b4cc06` (Phase 1)

## Phase 1 — reviewed 6 Dec, 97/97 tests green

No open items. Setup, routers, set-S fixtures and AGENTS.md rules accepted.

## Open items

- **R1 — MAJOR — OPEN.** The local `.env` now holds a working `ILMU_API_KEY` (checked: `GET /v1/models`
  returns 200), but nothing loads it: `anv/config.py` says ".env is loaded by the runner", and no runner does.
  So `scripts/reader_report.py`, `scripts/golden_set.py` and local `uvicorn` runs would see no key and fall
  back or fail. Done when: a small loader (python-dotenv pinned in requirements, or a 10-line parser) runs at
  startup for local scripts and the app, **never overrides variables already set** (Azure app settings win),
  never prints the key, and is skipped in tests (tests keep the fake client). Use it for the real-file
  reader and golden-set runs.
