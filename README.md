# ANV

A private AI workspace for a solo lawyer. Upload judgment PDFs; ANV reads,
tags and indexes them; ask a research question in BM or English and get a
brief organised by legal proposition — every point pinned to a verbatim quote
with a pinpoint citation that opens the PDF at that passage. Nothing is ever
invented.

- **Live URL:** https://anv-app.azurewebsites.net
- **Design spec:** [`docs/superpowers/specs/2026-12-05-anv-design.md`](docs/superpowers/specs/2026-12-05-anv-design.md)
- **How it was built:** ILMUcode wrote the product's code (see the commit
  history and `BUILD_LOG.md`). Claude wrote the spec and the review queue
  (`docs/reviews/claude-review.md`), and on 6 Dec, when the team's ILMUcode
  budget ran low, made review fixes (tagging, search ranking, reader edge
  cases, a server cache header) and visual polish itself. Every one of
  those commits starts "Claude clean-up:" or "Claude polish:" and carries
  Claude as co-author. Every AI call runs on ILMU models, in Malaysia, with
  the no-capture header on every request.

## Deploy (Azure App Service, spec §16.8)

Resource group `rg-anv`, plan `plan-anv` (B1, Linux), app `anv-app`
(Python 3.12, region `malaysiawest`). Always On enabled, health check on
`/healthz`, one worker, data under `/home/data` (network share — SQLite runs
with `journal_mode=DELETE` and a busy timeout).

**Startup command** — set once in Configuration → General settings →
Startup Command (`.deployment` is intentionally absent):

```
gunicorn -w 1 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:8000 --timeout 120 --forwarded-allow-ips='*' anv.asgi:app
```

`--forwarded-allow-ips='*'` lets uvicorn trust the Azure front-end's
`X-Forwarded-For` (the platform sits in front of the app; its direct
connection IP is an internal address). The login lockout keys on the real
client IP from that header.

App setting `SCM_DO_BUILD_DURING_DEPLOYMENT=true` makes Oryx run
`pip install -r requirements.txt` on each deploy. Deploys run from GitHub
`main` via Actions (`.github/workflows/deploy.yml`), which runs pytest first.

Secrets live in App Service Configuration → Application settings
(`ILMU_API_KEY`, `OWNER_PASSWORD_HASH`, `SESSION_SECRET`, `DISCORD_WEBHOOK_URL`,
`ICS_TOKEN`, `CRON_SECRET`); see `.env.example` for the full list. Until
`OWNER_PASSWORD_HASH` is set, the real workspace is disabled on the site and
the demo workspace is the only one served.

## Demo seeding (do this yourself — case files never go through git)

The deployed demo workspace starts empty. To load the verified public
judgments into it, pick ONE of these on your machine:

**Option A — seed a local database, then upload it via Kudu** (no case
files ever travel through the repo). This is how the live demo was loaded:
1. ` .venv/Scripts/python scripts/seed_demo.py "Case Files Public" --db data/seed/anv.db `
   (runs the real pipeline: catchword + AI tags, embeddings; needs
   `ILMU_API_KEY` in `.env`; refuses a database holding real-workspace
   rows). PDFs land beside it in `data/seed/data/demo/files/` — the app
   always reads files from `<database folder>/data/<workspace>/files/`.
2. Zip the **contents** of `data/seed/` (`anv.db` + `data/`). Check the
   database is in `journal_mode=DELETE` and no `-wal`/`-shm` files exist.
3. Stop the app. Kudu (`https://anv-app.scm.azurewebsites.net`) → File
   Manager → `/home/data/` → drop the zip on "Drag a Zip File here to
   extract". This **replaces the whole database, both workspaces** — never
   do it once the real workspace is in use.
4. Start the app; verify `/api/demo/documents` lists the judgments.

**App settings and Git Bash:** set paths such as `ANV_DATA_DIR=/home/data`
in the Azure portal, or run `az` with `MSYS_NO_PATHCONV=1` — Git Bash on
Windows otherwise rewrites `/home/data` to `C:/Program Files/Git/home/data`
(this happened on 6 Dec: the app then kept its data in temporary storage).

**Option B — seed on the server with the API key** (the pre-processed
demo of §8.10: everything is computed once, browsing costs nothing):
1. Set `ILMU_API_KEY` in App settings (already set).
2. From a machine with the repo and Azure CLI:
   `az webapp ssh -g rg-anv -n anv-app` (or Kudu bash), then inside:
   `python scripts/seed_demo.py "Case Files Public" --db /home/data/anv.db` — requires
   copying the case files to the server first via Kudu upload.
3. Verify `/api/demo/search?q=bail` returns results.

Option A is safer (no case files on the server beyond the demo's own
public judgments). Either way, **never commit the case files**.

## Local development

```
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt -r requirements-dev.txt
.venv/Scripts/python -m pytest          # run the suite
.venv/Scripts/python -m anv.main        # serve on 127.0.0.1:8000
```

The dev database is `data/anv.db` (git-ignored). Owner password hash for
deployment: `python -m anv.auth hash` (paste the output into the
`OWNER_PASSWORD_HASH` app setting).

## Agenda: hearings and appointments to Google Calendar

Hearing notices, appointment letters and client meeting letters are
recognised on upload (one mini model call classifies the document); the
dates in them land in the Agenda screen as **proposed** events. Approve
one and it becomes **confirmed** — then either press "Add to Google
Calendar" on the event card, or subscribe once in Google Calendar
(Other calendars → From URL) to the workspace feed at
`/feeds/<CALENDAR_FEED_TOKEN_...>.ics`, which carries every confirmed
event with its summary and a link back to the file. Set
`CALENDAR_FEED_TOKEN_REAL` and `CALENDAR_FEED_TOKEN_DEMO` (any long
random string) in App Service settings. Documents that are not legal
work (receipts, newsletters) are flagged "not a legal document" and
skipped.

## Folder sync on your laptop

The web app is the display; `scripts/anv_sync.py` mirrors the same
structure as real folders on your Windows laptop. Drop judgment PDFs into
an Inbox folder — each cycle uploads them to ANV, then files every case
into `<Law area>/<Sub-topic>`, `By court/<court>`, `By year/<yyyy>` and
`Clients/<client>` folders. One copy of each PDF lives in
`_All files`; every other appearance is a hard link, so the tree costs no
extra disk space. Files you send from your iPhone are downloaded and filed
the same way.

**Windows PowerShell** (Python 3.12, `pip install httpx`):

```powershell
python scripts\anv_sync.py --workspace demo --watch "$HOME\Downloads\ANV" --library "$HOME\Documents\ANV Library"
```

Add `--google` to also push **approved** (confirmed) events straight
into Google Calendar from the laptop — a one-time
`python scriptsnv_calendar.py --authorize` (OAuth Desktop client in
`config/google_client_secret.json`, git-ignored; token in the Windows
Credential Manager; nothing ever reaches the server or the repo). If
Google isn't authorised it logs one line and the .ics feed above still
covers the calendar.

It watches `--watch` every 10 seconds until you stop it (Ctrl+C). For a
single pass, add `--once`; to have the Inbox emptied once files are filed,
add `--move`. Defaults: `--url https://anv-app.azurewebsites.net`,
`--library ~/Documents/ANV Library`, `--watch
~/Documents/ANV Library/Inbox` (any folder works, `~/Downloads` included).
For the real workspace set `$env:ANV_PASSWORD = "…"` first — the script
logs in via `/api/real/login` and keeps the session cookie. Progress notes
land in `<library>/README.txt`; the sync state is `<library>/.anv_sync.json`
(never edit it by hand).

## Repo layout

- `anv/` — FastAPI app: `store/` (SQLite + tags + citations + FTS),
  `ilmu/` (the single wrapper every AI call goes through), `api/`, `auth.py`
- `web/` — vanilla JS/CSS PWA shell (no build step)
- `scripts/anv_sync.py` — laptop folder mirror (see above)
- `law_areas.json` — the top-level law-area folders (data, not code)
- `tests/base/` — shared-base suite (fake ILMU client, workspace isolation)
- `skills/` — one SKILL.md per team area (A–D)
- `docs/superpowers/specs/` — the approved design spec
