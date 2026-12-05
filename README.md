# ANV

A private AI workspace for a solo lawyer. Upload judgment PDFs; ANV reads,
tags and indexes them; ask a research question in BM or English and get a
brief organised by legal proposition — every point pinned to a verbatim quote
with a pinpoint citation that opens the PDF at that passage. Nothing is ever
invented.

- **Live URL:** https://anv-app.azurewebsites.net
- **Design spec:** [`docs/superpowers/specs/2026-12-05-anv-design.md`](docs/superpowers/specs/2026-12-05-anv-design.md)
- **How it was built:** Claude wrote the spec and reviews; ILMUcode wrote all
  the code (see commit history and `BUILD_LOG.md`). Every AI call runs on
  ILMU models, in Malaysia, with the no-capture header on every request.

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

**Option A — seed a local database, then upload it via Kudu/FTP** (no
case files ever travel through the repo):
1. ` .venv/Scripts/python scripts/seed_demo.py "Case Files Public" `
   (runs the real pipeline: catchword + AI tags, embeddings; needs
   `ILMU_API_KEY` in `.env`)
2. The seeded database is `data/demo-seed.db` (a fresh file — the
   script refuses any database holding real-workspace rows).
3. Upload **only** `data/demo-seed.db` to `/home/data/anv.db` on the
   App Service (Kudu console: `https://anv-app.scm.azurewebsites.net`
   → Debug console), after backing up the existing one, **plus
   `data/demo/files/`** to `/home/data/demo/files/`.
4. Restart the app; verify `/api/demo/tags` lists the topic tags.

**Option B — seed on the server with the API key** (the pre-processed
demo of §8.10: everything is computed once, browsing costs nothing):
1. Set `ILMU_API_KEY` in App settings (already set).
2. From a machine with the repo and Azure CLI:
   `az webapp ssh -g rg-anv -n anv-app` (or Kudu bash), then inside:
   `python scripts/seed_demo.py "Case Files Public" --live` — requires
   copying the case files to the server first via Kudu upload.
3. Verify `/api/demo/search?q=bail` returns results.

Option A is safer (no real files on the server long-term); Option B
gives the full pre-processed demo (embeddings + AI tags) that §8.10
specifies for judging. Either way, **never commit the case files**.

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

## Repo layout

- `anv/` — FastAPI app: `store/` (SQLite + tags + citations + FTS),
  `ilmu/` (the single wrapper every AI call goes through), `api/`, `auth.py`
- `web/` — vanilla JS/CSS PWA shell (no build step)
- `tests/base/` — shared-base suite (fake ILMU client, workspace isolation)
- `skills/` — one SKILL.md per team area (A–D)
- `docs/superpowers/specs/` — the approved design spec
