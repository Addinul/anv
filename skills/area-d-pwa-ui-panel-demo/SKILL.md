# ANV Area D — PWA Shell, UI, Runs-on-ILMU Panel, Demo Workspace, Deploy; Waveform as an extra

Part of the ANV workspace (spec: `docs/superpowers/specs/2026-12-05-anv-design.md`).
Owner: one team member on their own ILMUcode seat. Read the spec sections below before writing code.

**Priority (§15.2): Area D's core is the PWA shell, UI for waves 1–2 (upload judgments, topic
sorting, research brief + case list, digest text), Runs-on-ILMU panel, demo workspace and deploy.
The waveform, the voice-note UI and the spoken-briefing audio player are extras under §15.3.**

- **Contract:** the app is an installable PWA (manifest, service worker, HTTPS) where Android
  Share → ANV delivers files to the Inbox (F13); the UI is premium and calm — no build step,
  vanilla JS modules + CSS served by FastAPI (and the shell for everything the other areas build);
  the waveform — Canvas 2D, 3–4 layered flowing waves with soft additive glow driven by a Web Audio
  `AnalyserNode`, with idle / listening / thinking / speaking states, 60 fps on a mid-range Android
  phone, static line under `prefers-reduced-motion` — is an **extra** (§15.3): no waveform means no
  change to any core page; the "Runs on ILMU" panel lists every AI call — time, feature, model,
  tokens, est. RM, plan/PAYG, latency, "processed in Malaysia", "content not stored" (F12); the
  demo workspace is a seeded, pre-processed, made-up workspace any judge can open without signing
  up, resetting at 03:00 MYT and via `POST /demo/reset`, with credit caps and friendly pause
  messages (F14). Area D also owns deploy (HTTPS, always-on for the scheduler) and the demo video.

## Extras rules (§15.3 — waveform, voice-note UI, spoken-briefing player)

The waveform and every voice/spoken-briefing UI element must obey all of these; they must never
weaken the client's own features:

1. **Built last.** No extra starts until wave 1's tests and golden set pass on the live URL.
2. **Off the core path.** Extras live in their own modules behind a setting (`features.waveform`,
   `features.voice`, `features.tts`). Turning one off, or it failing, changes nothing else — the
   voice-note UI hides cleanly when `features.voice` is off; the briefing shows text only when
   `features.tts` is off.
3. **Fail alone.** A failing extra never blocks a page, a search or a filing.
4. **No cost to speed.** Extras add no latency to upload, sorting or search (render after the
   response, or on demand).
5. **Own budget.** Extras draw from their own daily RM cap, so they can't starve search or the
   reader.
6. **Own tests.** Each extra has tests, and the full core suite still runs green with all extras
   switched off.
7. **First to cut.** If anything in waves 1–2 is late, extras are dropped first (§11 cut order:
   waveform first).

## Details that must hold (spec §8.7–§8.10, §11)

- **PWA:** `manifest.webmanifest` with icons, `display: standalone`, `share_target` (POST,
  `multipart/form-data`, `files` accepting PDF/DOCX/images, `text` for the optional sender note).
  Service worker caches the app shell **only, never documents**. HTTPS is required (mic + install).
- **Waveform (extra, §15.3):** states idle (slow breathing line), listening (mic `AnalyserNode`),
  thinking (gentle shimmer), speaking (playing audio). Feel: premium, calm, never jittery — like
  Gemini Live's voice mode. Renders only when `features.waveform` is on; a static line under
  `prefers-reduced-motion`; its absence changes no other page.
- **Runs on ILMU panel:** reads `ai_calls` (written by the `ilmu/` wrapper, owned by the shared
  base). Last 50 calls, totals per model, fixed line "AI processing: ILMU API, Malaysia. Content
  storage: off for every request." If hosting is not in Malaysia, the panel says where the app
  itself is hosted — no overclaiming.
- **Demo workspace:** seed 3 made-up clients, 5 matters, ~15 made-up client documents, ~15 public
  judgments (from the Malaysian judiciary's public judgment portal — **never** law-report PDFs such
  as MLJ/CLJ, which are copyrighted), events relative to today, two pre-made digests with audio.
  Everything pre-processed so browsing the demo costs nothing; suggested chips served from stored
  results; free-form queries live but capped (daily PAYG cap, default RM1/day, tracked from
  `ai_calls.est_rm`; 30 AI calls/hour per visitor; real workspace RM2/day). On cap / 402 / 429 the
  UI says "Live AI is paused for the demo today. The examples above still work." — never a raw
  error. The demo workspace **can never read real-workspace rows**. No real client data in the demo,
  the video, the repo or the proof of use.
- **Auth:** single owner account, `OWNER_PASSWORD_HASH` from env, session cookie (HttpOnly,
  Secure, SameSite=Lax). Demo needs no login.
- **Deploy:** must be live and HTTPS by end of 5 Dec (skeleton) with always-on hosting for the
  scheduler; the URL must keep working until 14 Dec (Top 10: until Finals in Jan 2027).
- **Files it owns:** `web/` (app shell, all UI, waveform, panel, manifest, service worker), the
  demo seed + reset endpoints, deploy config, and tests under `tests/area_d/`.

## Tests that prove it works (spec §9)

- Demo workspace isolation: demo requests can never read real-workspace rows.
- Share-target POST lands files in the Inbox (also asserted in Area A — both areas should keep a
  copy of this check).
- Cap logic: demo daily PAYG cap and 30-calls/hour ceiling trip the friendly pause message; 402 /
  429 from ILMU produce the friendly message, not a raw error.
- Digest slot uses `ANV_DEMO_DAILY_CAP_RM` / `ANV_REAL_DAILY_CAP_RM` from env with sane defaults.
- Auth: real workspace requires login; demo route works without.
- Extras rules (§15.3): the full core suite runs green with `features.waveform`, `features.voice`
  and `features.tts` switched off; a failing waveform or audio player never blocks a page, search
  or filing; the voice-note UI hides cleanly when its feature setting is off.
- Manual checks before submit: install the PWA on an Android phone; share a PDF from WhatsApp;
  record a BM voice note; play a briefing; open the live URL in a private window as a judge would.
  PWA install + share target, waveform frame rate and reduced-motion fallback are verified by
  browser automation / manually — write what was actually checked into the BUILD_LOG.
