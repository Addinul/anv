# ANV — ILMUcode build log

One line per ILMUcode session (who, goal, tokens, result), per spec §10.

| Date | Who | Goal | Tokens | Result |
|---|---|---|---|---|
| 2026-12-05 | Addin (ILMUcode, seat 1) | Repo setup: read spec, init git, .gitignore + .env.example, turn spec §10 areas A–D into ILMUcode skills, AGENTS.md working rules, BUILD_LOG | ~28K | Done: scaffolding committed and pushed; no features coded yet |
| 2026-12-05 | Addin (seat 1) | Spec §13–§15 incorporated; skills updated (A topic sorting, B §14 layouts/brief/golden set, C/D extras rules) | ~22K | Done: 2 commits pushed |
| 2026-12-05 | Addin (seat 1) | Spec §16 incorporated (tags, PDF-only, iPhone, proposition brief); skills + AGENTS.md updated; shared base built: schema incl. tags + citations, ILMU wrapper (headers, ai_calls logging, RM rates), route skeleton, static shell, fake client, tests/base | ~55K | Done: 17/17 tests green; pushed |
| 2026-12-05 | Addin (seat 1) | Spec §16.7 (bail = test case only) + §16.8 (Azure hosting); skills de-bailed with no-topic-wording test; Azure App Service created in malaysiawest (B1, Linux, PY3.12, Always On, /healthz — southeastasia blocked by subscription region policy) | ~60K | Done: app created; early deploy attempts failed on publish-profile auth |
| 2026-12-05 | Addin (seat 1) | Claude review fixes 1–13 (txn-free AI logging, rerank endpoint, make_client, caps + AIUnavailable, owner login, unique tags, FTS triggers, isolation, data/ DB, glm-5.3 plan, workflow + SCM + startup + pinned reqs, README); deploy settings applied on the app | ~95K | Done: 58/58 tests green, 7 commits, pushed → deploy workflow triggered |
| 2026-12-05 | Addin (seat 1) | Deploy finished: spec §16.8 Malaysia West committed; startup command + ANV_HOST_REGION + SESSION_SECRET/ICS_TOKEN/CRON_SECRET (generated, never printed) set on the app; GitHub deploy secrets refreshed; deploy workflow green | ~35K | Done: https://anv-app.azurewebsites.net/healthz returns {"ok": true}; 58/58 tests |
| 2026-12-05 | Addin (seat 1) | Claude probe fixes 1–7: enforced no-AI-during-write rule (park fallback removed), cap on all five methods with MYT midnight boundary, ILMU billing error codes + bare-429 rate-limit retry, scoped helpers with params + FTS/document_tags, rerank relevance_score shape, login lockout 5×/IP/15min; tzdata dependency | ~120K | Done: 75/75 tests; 5 commits; pushed → deploys green |
| 2026-12-05 | Addin (seat 1) | Claude recheck fixes: (1) write guard is now thread-safe — contextvar depth, write=True only, reads never set it, interleaved contexts can't stick the flag; (2) login lockout keys on the real client IP from X-Forwarded-For (Azure :port stripped), startup command gains --forwarded-allow-ips='*' | ~45K | Done: 82/82 tests; 2 commits; pushed; deploy green |
