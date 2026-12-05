# ANV Area C — Assistant Tools; Calendar, Digests and Voice Notes as extras

Part of the ANV workspace (spec: `docs/superpowers/specs/2026-12-05-anv-design.md`).
Owner: one team member on their own ILMUcode seat. Read the spec sections below before writing code.
**§16 overrides §15.2 and earlier sections where they differ; the Real User is on iPhone and does
not stress the calendar.**

- **Contract:** quick questions are answered by a chat agent on `ilmu-glm-5.3-flash` with **tools
  only** — numbers and names come from database tools, never from model text, and replies come in
  the language he used (F7). **Calendar + agenda + .ics + digests and voice notes are extras under
  §16.6** (he doesn't stress the calendar), built under the §15.3 rules: behind feature settings,
  failing alone, own budget, first to cut. The core is the assistant; everything else in this
  skill is an extra.

## Core: quick questions (F7, §8.4)

- Chat agent on `ilmu-glm-5.3-flash` with tools only (no free-text facts):
  `count_matters(period)`, `list_matters(filter)`, `list_documents(sender|client|matter|period|type)`,
  `upcoming_events(days)`, `find_matter(name)`, `search_library(query)`, `get_brief(matter)`.
  Rules: numbers and names in the answer must come from tool results; if no tool fits, say what it
  can answer. Replies in the language he used.

## Extras (§16.6 + §15.3 rules)

Calendar (in-app agenda + `GET /cal/<secret>.ics`), digests (APScheduler at 08:30 / 12:30 / 17:30
MYT, in-app + Discord text) and voice notes (record → `ilmu-asr-v4.2` → proposal → approve) are
**extras**. All the §15.3 rules apply, summarised:

1. **Built last.** No extra starts until wave 1's tests and golden set pass on the live URL.
2. **Off the core path.** Extras live in their own modules behind a setting (`features.calendar`,
   `features.digest`, `features.voice`, `features.tts`). Turning one off, or it failing, changes
   nothing else.
3. **Fail alone.** If TTS fails, the digest still goes out as text; if ASR fails, the voice button
   says so and typing still works. An extra never blocks a page, a search or a filing.
4. **No cost to speed.** Extras add no latency to upload, sorting or search (run them after the
   response, or on demand).
5. **Own budget.** Extras draw from their own daily RM cap, so they can't starve search or the
   reader.
6. **Own tests.** Each extra has tests, and the full core suite still runs green with all extras
   switched off.
7. **First to cut.** If anything in waves 1–2 is late, extras are dropped first.

### Details if/when built (spec §8.5–§8.7)

- **Calendar (F8):** in-app agenda reads `events` directly; .ics serves only `status='confirmed'`
  events; secret is a random 32-byte token (`ICS_TOKEN` env), rotatable in Settings. He uses
  Google Calendar on iPhone; tell him subscribed feeds refresh slowly — the in-app agenda and
  digest are the up-to-date view.
- **Digest (F9):** APScheduler, timezone `Asia/Kuala_Lumpur`; content assembled from the database
  (today's events, deadlines in 7 days, documents since the last digest grouped by sender/client,
  open Needs-review count, suggested prep blocks in free time before deadlines); the LLM only
  turns assembled facts into short prose in the chosen language; text under ~1,500 characters.
  Delivery in-app + Discord webhook (`DISCORD_WEBHOOK_URL`). Keep-alive: always-on hosting, or
  external cron calls `POST /digest/run/<slot>` with `CRON_SECRET`.
- **TTS (extra):** `response_format: mp3`, pronunciation dictionary (`"v.": "lawan"/"versus"`,
  `"En.": "Encik"`, `"Pn.": "Puan"`, `"Sdn Bhd": "Sendirian Berhad"`, `"ex parte": "eks parti"`).
- **Voice notes (extra):** `MediaRecorder` (webm/opus) — note iOS Safari records audio/mp4 on
  iPhone; backend converts if ILMU ASR needs another format. Date resolution in MYT ("esok" =
  tomorrow, "lusa" = day after).

## Tests that prove it works (spec §9)

All with the fake ILMU client unless marked live.

- Quick-question tools return exact counts and lists; replies match the user's language; no
  numbers invented when a tool returned none; agent says what it can answer when no tool fits.
- Extras (only if/when built): digest assembly for a fixed clock; scheduler fires at the MYT
  times; .ics output validates and **excludes unconfirmed events**; rotating the secret
  invalidates the old link; voice-note path end-to-end.
- The full core suite runs green with all extras switched off (§15.3 rule 6).
