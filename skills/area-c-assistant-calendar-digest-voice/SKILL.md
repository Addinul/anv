# ANV Area C — Assistant Tools, Calendar, Digests, TTS, Voice Notes

Part of the ANV workspace (spec: `docs/superpowers/specs/2026-12-05-anv-design.md`).
Owner: one team member on their own ILMUcode seat. Read the spec sections below before writing code.

- **Contract:** quick questions are answered by a chat agent on `ilmu-glm-5.3-flash` with **tools
  only** — numbers and names come from database tools, never from model text, and replies come in
  the language he used (F7); the calendar shows an in-app agenda driven directly by the `events`
  table plus a private `GET /cal/<secret>.ics` feed of confirmed events, secret rotatable in
  Settings (F8); digests fire at 08:30 / 12:30 / 17:30 MYT (APScheduler, timezone
  `Asia/Kuala_Lumpur`), assembled from the database with the LLM only writing prose, delivered
  in-app and to the Discord webhook with an MP3 spoken version via `ilmu-tts-v2.1` (F9); voice
  notes go record → `ilmu-asr-v4.2` → transcript shown → agent parses into a proposed event / task
  / matter note with MYT-resolved dates → Approve → spoken read-back (F10).

## Details that must hold (spec §8.4–§8.7)

- Agent tools (no free-text facts): `count_matters(period)`, `list_matters(filter)`,
  `list_documents(sender|client|matter|period|type)`, `upcoming_events(days)`, `find_matter(name)`,
  `search_library(query)`, `get_brief(matter)`. If no tool fits, the agent says what it can answer.
- .ics: only `status='confirmed'` events; secret is a random 32-byte token (`ICS_TOKEN` env),
  rotatable. Tell the user Google Calendar refreshes subscribed feeds slowly — the in-app agenda
  and digest are the up-to-date view.
- Digest content: today's events, deadlines in 7 days, documents since the last digest grouped by
  sender/client, open Needs-review count, suggested prep blocks in free time before deadlines.
  Digest text under ~1,500 characters; 12:30 and 17:30 slots follow §6 U4.
- TTS: `response_format: mp3`, pronunciation dictionary (`"v.": "lawan"/"versus"`, `"En.":
  "Encik"`, `"Pn.": "Puan"`, `"Sdn Bhd": "Sendirian Berhad"`, `"ex parte": "eks parti"`).
  Voice notes read back with the same voice after Approve.
- Voice notes: `MediaRecorder` (webm/opus) in the PWA; backend converts format if ILMU ASR needs
  another. Date resolution in MYT ("esok" = tomorrow, "lusa" = day after).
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
- Voice-note path: recording → transcript → proposal (event/task/note) with MYT dates → approve →
  event/task created + audit row + TTS read-back produced.
