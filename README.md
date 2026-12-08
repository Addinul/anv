# Oratrice

*formerly ANV; the code and the URL still say anv*

A private AI workspace for a solo Malaysian lawyer. He drops in judgments,
client letters, emails and hearing notices; Oratrice reads each file, sorts it
into folders by law area, court and year, and pulls the dates out of letters
and notices for him to approve into his calendar. He can ask a research
question in English or Bahasa Malaysia and get a brief where every point is a
verbatim quote from his own files, with a pinpoint citation that opens the PDF
at that passage. Nothing is ever invented.

![Oratrice](docs/manual/img/banner.jpg)

## Team

Team **ANV**, ILMUcode Jom Bina 2026. Most of the build ran through one
shared ILMUcode seat on the owner's account, so most commits carry his
name. Each teammate adds their own line below from their own GitHub
account.

- **Addinul Hakim bin Bahari@Ahmad** (`@Addinul`): repo owner; ran the ILMUcode sessions, deploys, worked with our real user, gathered his feedback (e.g. the "set another date" request), Recorded the real-use session, and handled consent and privacy (blurring names), Wrote the submission description, README or judge's guide, Project management: build-week plan, splitting work into areas A–D (skills/)

- **Nurul Iffah binti Rushdi**:Infrastructure and setup; Set up Azure App Service in Malaysia West: resource group, plan, startup command, Always On, health check, Set up the Discord server, channels and the webhook for updates, Managed the ILMU API key, budget and ILMUcode seat usage and Set the Azure app settings and secrets (ILMU key, session secret, calendar tokens, Discord webhook)

- **Adam Haris bin Jusoh**: UI/UX Quality Assurance (QA) Analyst; Design pass and restyle exploration (Adam's adam/taste-redesign branch is real evidence),Reviewed mock-ups and picked the options for the loader, tabs, Today screen and landing, Bahasa Malaysia copy for the landing page and UI,Logo, quill icon and banner image 

- **Luqmanul Hakim bin Hanafi**: Data and legal content; Found and checked the public Malaysian judgments for the demo (docs/demo-sources.md: downloaded each PDF, confirmed case details and topic), Flagged judgments that print IC or passport numbers for masking, Wrote the fictional demo letters, emails and hearing notices, Wrote and checked the research test questions (the golden set) in English and BM, Checked the AI case summaries against the real headnotes

## Links

- **Live app:** https://anv-app.azurewebsites.net (press **Try the demo**, no password)
- **Demo video:** `DEMO_VIDEO_URL`
- **Discord server for updates:** https://discord.gg/6YUu2xNtj9
- **User manual:** [`docs/manual/README.md`](docs/manual/README.md)
- **Judge's guide:** [`docs/JUDGES.md`](docs/JUDGES.md)

## Try it in 5 minutes

1. Open the [live app](https://anv-app.azurewebsites.net) and press
   **Try the demo** — no password needed.
2. On **Today**, look at the next-up card and the "New since" list.
3. On **Ask**, type `can bail be granted for a non-bailable offence?` and
   press Enter. Every point in the brief has a quote and a grey pill with
   the case and paragraph. Tap **Show me** and the PDF opens at that exact
   passage.
4. On **Calendar**, see the dates waiting for an OK, and try
   **Set another date** on one (use **Reset the demo dates** when you are
   done — the demo is shared).
5. On **Inbox**, upload a sample file from
   [`docs/manual/samples/`](docs/manual/samples/) and watch it be read,
   sorted and (if it has a date) proposed on Calendar.

More detail, including a BM question and one that should find nothing:
the [judge's guide](docs/JUDGES.md).

## The problem and who it's for

Our real user is a practising lawyer in Malaysia who works alone. General
chatbots made up case citations for him — a fabricated citation put before
a court can cost a lawyer his credibility, so he stopped trusting them. His
judgments, client letters and hearing notices pile up in his Downloads
folder, and dates buried in letters get missed. Oratrice is his private
workspace: it answers only from the files he actually has.

## What makes it different

- **Every answer is quoted from your own files.** Each point in a research
  brief carries a verbatim quote and a pinpoint citation (paragraph or
  page); tap "Show me" and the PDF opens at that passage. It never cites
  a case he doesn't have, and when nothing matches, it says so.
- **Dates only enter the calendar after the lawyer says OK.** Dates pulled
  from hearing notices and letters wait as proposed events; he approves
  them, sets another date, or ignores them.
- **Bahasa Malaysia and English.** Ask a research question in either
  language; judgments in both are read and indexed.
- **Runs on ILMU in Malaysia.** Every AI call uses ILMU models hosted in
  Azure Malaysia West, with the no-capture header on every request, and
  is logged on screen with its model and cost.

## Built with ILMUcode

ILMUcode built the product. Session by session (every one recorded in
[`BUILD_LOG.md`](BUILD_LOG.md)):

- the **reader** that understands Malaysian judgments in 5 layouts
  (LexisNexis MLJ reported and unreported, court-portal, generic and
  scanned fallbacks) — cover sheets and e-filing footers stripped,
  paragraphs split, pinpoints found, NRIC numbers masked;
- **tagging** into law-area, court and year folders (tags, not copies),
  including AI tags for judgments without publisher catchwords;
- **hybrid search** (tag-first, then FTS5 + vectors + reranker) and the
  **cited research brief** — every point a verified quote with a pinpoint,
  "Show me" opening the PDF at the passage, landmark / most-recent /
  not-in-library computed from the citation graph in the database;
- **the web app screens** — Inbox, Library, Ask, the file card, Calendar,
  Update, Runs on ILMU, the first landing page, the rebuilt Today hub;
  the PWA shell, the phone layout and the loading and skeleton screens
  (Claude made the first Today screen and the daily updates, and the
  final Oratrice landing gate on top of ILMUcode's landing page, all in
  labelled "Claude polish:" commits);
- the **laptop folder sync** (`scripts/anv_sync.py`) that mirrors the
  library into real Windows folders (one copy, hard links) and the
  **Google Calendar helper** (`scripts/anv_calendar.py`);
- the **calendar** itself: dates proposed from letters and notices,
  the OK / set-another-date / ignore flow, the .ics feed;
- **AI case summaries** checked against the publisher's headnote, and the
  **file card for letters, emails and notices**.

The AI calls run on ILMU models through the single wrapper in `anv/ilmu/`:
`ilmu-glm-5.3` and `ilmu-glm-5.3-flash` for chat, `ilmu-mini-v3.3` for
small classification and summary calls, `ilmu-embedding-v1` and
`bge-reranker` for retrieval — every request with
`X-ILMU-No-Capture: true`, every call logged with tokens, cost and region.

### Tools and how much each did

| Tool | Role |
|---|---|
| **ILMUcode** (YTL AI Labs) | Wrote the product code (~85% of code lines) |
| **ILMU models** (YTL AI Labs) | Every AI call in the running app |
| **Claude** (Anthropic) | Wrote the spec, reviewed the code, made labelled "Claude clean-up:" / "Claude polish:" commits (~15%) |
| **Impeccable** (design skill) | One design polish pass, run by Claude with the owner's approval |
| Azure App Service (Malaysia West) | Hosting |
| GitHub Actions | Test + deploy pipeline |
| Discord / Google Calendar | Updates channel / calendar push and .ics feed |

Code-line share, measured on this repository (not guessed):

```
git log --no-merges --numstat --pretty=format:"%H|%s" -- anv web scripts tests
```

counting added+removed lines under `anv/ web/ scripts/ tests/`, split by
whether the commit message starts with "Claude". Result on 8 Dec 2026:
**ILMUcode ≈ 85%, Claude ≈ 15%** of code lines (17,110 vs 3,190 of
20,300 lines). The repository's first commit (6 Dec, "Claude review:
split remaining work …", 9,519 code lines) is counted as ILMUcode: it is
the 1–5 Dec ILMUcode work brought over from the owner's previous laptop
in one commit — `BUILD_LOG.md` lists those sessions as ILMUcode — and its
message starts "Claude review:" only because it was committed together
with Claude's review notes.


## How it was built

ILMUcode wrote the product's code (see [`BUILD_LOG.md`](BUILD_LOG.md) and
the commit history). Claude (Anthropic) wrote the spec, reviewed the code
and made labelled polish commits ("Claude clean-up:" / "Claude polish:")
— on 6 Dec, when the team's ILMUcode budget ran low, it also made review
fixes itself (tagging, search ranking, reader edge cases, a server cache
header) and visual polish, each commit labelled and carrying Claude as
co-author. One design polish pass used the `impeccable` design skill, run
by Claude with the owner's approval.

### Commit history note

The 1–5 Dec work was done on the owner's previous laptop. When he switched
laptops, those commits did not come across, so the repository starts on
6 Dec with one large commit that carries the whole shared base. The
sessions from 1–5 Dec are still recorded line by line in
[`BUILD_LOG.md`](BUILD_LOG.md).

## Credits and third-party components

- **ILMU models and ILMUcode** (YTL AI Labs) — the AI and the tool that
  wrote the product; the ILMUcode logo appears with permission of the
  organisers as "Powered by ILMUcode".
- **Python libraries** (from `requirements.txt`): FastAPI, Uvicorn,
  Gunicorn, httpx, pypdf, the OpenAI Python client (used only as the
  client for ILMU's OpenAI-compatible API), RapidFuzz, NumPy,
  python-multipart, tzdata.
- **Dev and tooling** (from `requirements-dev.txt` and `scripts/`):
  pytest; the Google API client libraries (`google-auth`,
  `google-oauthlib` … via `scripts/anv_calendar.py`) for the laptop
  Google Calendar push; keyring (OS keyring for the Google token).
- **SQLite** with the FTS5 full-text extension — the only database.
- **Fonts** (Google Fonts): Inter, Source Serif 4 and Italianno.
- **Impeccable** design skill — used once by Claude for a polish pass
  (see `BUILD_LOG.md`).
- **Claude by Anthropic** — spec, code review, labelled clean-up and
  polish commits.
- **Microsoft Azure App Service** — hosting (Malaysia West).
- **GitHub Actions** — test and deploy pipeline.
- **Discord webhooks** — the updates channel.
- **Google Calendar API** — the laptop calendar push (the .ics feed is
  served by the app itself).
- **Public judgments from the Malaysian judiciary** (kehakiman.gov.my /
  e-Court portals) — the demo library, curated in
  [`docs/demo-sources.md`](docs/demo-sources.md); client files in the
  demo are fictional.

---

# For developers

- **Live URL:** https://anv-app.azurewebsites.net
- **Design spec:** [`docs/superpowers/specs/2026-12-05-anv-design.md`](docs/superpowers/specs/2026-12-05-anv-design.md)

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
an Inbox folder — each cycle uploads them to Oratrice, then files every case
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

- `anv/` — FastAPI app (the old product name; see the top of this file):
  `store/` (SQLite + tags + citations + FTS), `ilmu/` (the single wrapper
  every AI call goes through), `api/`, `auth.py`
- `web/` — vanilla JS/CSS PWA shell (no build step)
- `scripts/anv_sync.py` — laptop folder mirror (see above)
- `law_areas.json` — the top-level law-area folders (data, not code)
- `tests/base/` — shared-base suite (fake ILMU client, workspace isolation)
- `skills/` — one SKILL.md per team area (A–D)
- `docs/superpowers/specs/` — the approved design spec
- `docs/JUDGES.md` — the judge's guide; `docs/manual/` — the user manual
