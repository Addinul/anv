# ANV Area C — Assistant Tools, Calendar, Digests; Voice Notes and Spoken Briefing as extras

Part of the ANV workspace (spec: `docs/superpowers/specs/2026-12-05-anv-design.md`).
Owner: one team member on their own ILMUcode seat. Read the spec sections below before writing code.

**Priority (§15.2): Wave 2 = quick questions, calendar/agenda/.ics, digest as in-app + Discord text,
Runs on ILMU panel inputs. Voice notes and the spoken (TTS) briefing are extras — see "Extras
rules" below.**

- **Contract:** quick questions are answered by a chat agent on `ilmu-glm-5.3-flash` with **tools
  only** — numbers and names come from database tools, never from model text, and replies come in
  the language he used (F7); the calendar shows an in-app agenda driven directly by the `events`
  table plus a private `GET /cal/<secret>.ics` feed of confirmed events, secret rotatable in
  Settings (F8); digests fire at 08:30 / 12:30 / 17:30 MYT (APScheduler, timezone
  `Asia/Kuala_Lumpur`), assembled from the database with the LLM only writing prose, delivered
  in-app and to the Discord webhook as text (F9). Voice notes (record → `ilmu-asr-v4.2` →
  transcript shown → agent parses into a proposed event / task / matter note with MYT-resolved
  dates → Approve → spoken read-back) and the digest MP3 via `ilmu-tts-v2.1` are **extras under
  §15.3**, built last and behind feature settings.

## Extras rules (§15.3 — voice notes, spoken briefing)

Voice notes, spoken briefing (TTS audio) and any other extra must obey all of these; they must
never weaken the client's own features:

1. **Built last.** No extra starts until wave 1's tests and golden set pass on the live URL.
2. **Off the core path.** Extras live in their own modules behind a setting (`features.voice`,
   `features.tts`). Turning one off, or it failing, changes nothing else.
3. **Fail alone.** If TTS fails, the digest still goes out as text; if ASR fails, the voice button
   says so and typing still works. An extra never blocks a page, a search or a filing.
4. **No cost to speed.** Extras add no latency to upload, sorting or search (run them after the
   response, or on demand).
5. **Own budget.** Extras draw from their own daily RM cap, so they can't starve search or the
   reader.
6. **Own tests.** Each extra has tests, and the full core suite still runs green with all extras
   switched off.
7. **First to cut.** If anything in waves 1–2 is late, extras are dropped first.

## Details that must hold (spec §8.4–§8.7)

- Agent tools (no free-text facts): `count_matters(period)`, `list_matters(filter)`,
  `list_documents(sender|client|matter|period|type)`, `upcoming_events(days)`, `find_matter(name)`,
  `search_library(query)`, `get_brief(matter)`. If no tool fits, the agent says what it can answer.
- .ics: only `status='confirmed'` events; secret is a random 32-byte token (`ICS_TOKEN` env),
  rotatable. Tell the user Google Calendar refreshes subscribed feeds slowly — the in-app agenda
  and digest are the up-to-date view.
- Digest content: today's events, deadlines in 7 days, documents since the last digest grouped by
  sender/client, open Needs-review count, suggested prep blocks in free time before deadlines.
  Digest text under ~1,500 characters; 12:30 and 17:30 slots follow §6 U4. The MP3 version is an
  extra (§15.3): when `features.tts` is off or TTS fails, the digest still goes out as text.
- TTS (extra): `response_format: mp3`, pronunciation dictionary (`"v.": "lawan"/"versus"`, `"En.":
  "Encik"`, `"Pn.": "Puan"`, `"Sdn Bhd": "Sendirian Berhad"`, `"ex parte": "eks parti"`).
  Voice-note read-back uses the same voice after Approve, only when `features.voice` and
  `features.tts` are on.
- Voice notes (extra, §15.3): `MediaRecorder` (webm/opus) in the PWA; backend converts format if
  ILMU ASR needs another. Date resolution in MYT ("esok" = tomorrow, "lusa" = day after). If ASR
  fails, the voice button says so and typing still works.
- Keep-alive: scheduler needs always-on hosting, or an external cron calls
  `POST /digest/run/<slot>` with `CRON_SECRET`.
- **Files it owns:** `assistant/` (chat agent + DB tools, voice-note parsing), `calendar/`
  (agenda + .ics), `digest/` (compose, schedule, Discord, TTS), plus tests under `tests/area_c/`.

## Tests that prove it works (spec §9)

All with the fake ILMU client unless marked live.

- Quick-question tools return exact counts and lists (e.g. "files from En. Rahman" via
  `documents.sender` and matter client); replies match the user's language; no numbers invented
  when a tool returned none.
- Digest assembly for a fixed clock; scheduler fires at the MYT times (08:30 / 12:30 / 17:30);
  Discord webhook receives text + MP3.
- .ics output validates and **excludes unconfirmed events**; rotating the secret invalidates the
  old link.
- Voice-note path (extra, only with `features.voice` on): recording → transcript → proposal
  (event/task/note) with MYT dates → approve → event/task created + audit row + TTS read-back
  produced when `features.tts` is also on.
- Extras rules (§15.3): the full core suite runs green with `features.voice` and `features.tts`
  switched off; TTS failure still sends the digest as text; ASR failure disables only the voice
  button (typing still works); extras draw from their own daily RM cap.
