# Oratrice — user manual

One section per screen, in the order a new user meets them. Oratrice was
called **ANV** during the build, so the code and the URL still say "anv" —
one product, two names.

- [Back to the README](../../README.md) · [Judge's guide](../JUDGES.md)
- **Live app:** <https://anv-app.azurewebsites.net> — press
  **Try the demo** (no password); **Sign in** is the private workspace.

## 1. Landing

![Landing](img/01-landing.jpg)

The landing page shows the Oratrice wordmark with its tagline, and the
EN / BM toggle at the top right (switching replays the intro in the other
language). **Try the demo** enters the shared demo workspace — public
Malaysian judgments and fictional client files, no password. **Sign in**
opens the private workspace's password box. "Powered by ILMUcode" sits at
the bottom.

## 2. Today

![Today](img/02-today.png)

The first screen inside: a day line and greeting, the next-up card
("Nothing in your calendar for the next two weeks." when it's clear),
three count tiles — new files, this week, to approve — and the new files
list ("Nothing new came in." when empty). Below: **Your folders** (the
law-area roll-up), **Your update** (when the next digest goes to
Discord), and the **Find the pattern** ask box with suggested topic tags
to tap. "Runs on ILMU" at the bottom links to the AI log. On a computer a
sidebar; on a phone, bottom tabs (see section 14).

## 3. New since

![New since](img/03-new-since.png)

Everything that arrived, folded by group (new judgments, letters,
notices) — headings start closed; tap one to unfold. Each item links to
its file card.

## 4. Inbox (upload)

![Inbox upload](img/04-inbox-upload.png)

Drop PDFs on the dashed area (or **Choose files**); PDFs only, 25 MB
each. Each uploaded file is read, tagged and indexed — never shared.
Files land in the list below with their status: judgments get tags, a
summary and a link to the file card; scanned files say
"scanned — OCR is not enabled yet" and stay in the Inbox; non-legal
files (receipts, newsletters) are flagged "not a legal document · kept
out of the library". The sample files in
[`samples/`](samples/) are fictional and safe to try.

## 5. Library

![Library filters](img/05-library-filters.png)

The judgment list with a search box (jumps to Ask) and filters: topic
(a parent/child tree), court, year and language. Combine filters to
slice the library; each card shows its summary and tags and opens the
file card. A hint at the bottom links to the laptop folder sync.

## 6. Ask (research)

![Ask brief](img/06-ask-brief.png)

Type a legal question in English or BM and press Enter. The brief shows
"From your library: N matching files", a Landmark line, a Most recent
line and Not-in-your-library counts (real cases the library's judgments
cite but you don't have — clearly labelled, never quoted). Below,
principles and two columns ("Supports your position" /
"Against your position"): every point is a quote from your own files
with a grey source chip showing the case and its pinpoint. **Copy as
submission outline** puts the whole brief on the clipboard, formatted
with citations. When nothing matches, the brief comes back empty —
nothing is invented.

## 7. Show me (PDF at the quote)

![Show me PDF](img/07-show-me-pdf.png)

Tap a source chip (or **Show me**) on any point: the PDF opens at that
exact passage, with each paragraph's pinpoint (like `[8] · PDF p.9`)
shown beside it, so the quote can be checked in seconds.

## 8. File card — judgment

![File card judgment](img/08-file-card-judgment.png)

The judgment's title, court, date and tags; the **AI summary · check it
against the judgment** beside the publisher's own headnote — two
summaries of the same case, so the AI can be checked; **Authority for**
(what this case decides, with links to the pages); **Cited in /
Cited by** (the citation graph inside your library); **Open PDF**.

## 9. File card — letter, email or notice

![File card letter](img/09-file-card-letter.png)

Client files show their type and received date, a summary of what the
letter says, **Dates from this file** — the dates Oratrice read out of
it, each tagged "needs your OK" and linking to Calendar — its tags, and
**Open PDF**. No judgment furniture; it's a letter, and the card says
so.

## 10. Calendar — dates that need an OK

![Calendar needs OK](img/10-calendar-needs-ok.png)

"Needs your OK" lists the dates read out of hearing notices and letters,
each with the file it came from (tap the title to open it). **Approve**
confirms the date; **Set another date** reschedules it; **Not an event**
removes it. Confirmed events move to "Coming up" with an
**Add to Google Calendar** link, and the page offers the .ics feed link
(subscribe once in Google Calendar → Other calendars → From URL and
every confirmed event syncs).

## 11. Set another date

![Set another date](img/11-set-another-date.png)

Pressing **Set another date** opens a date-time picker on the card; pick
the new slot and **Save**. The event keeps its link to the file it came
from. (In the shared demo, press **Reset the demo dates** at the bottom
of the Calendar page before you leave.)

## 12. Update — to Discord

![Update Discord](img/12-update-discord.png)

"Your update" goes to Discord at 8:30am, 12:30pm and 5:30pm (Malaysia
time). **Preview** shows what the next update would say; **Send me an
update now** posts it immediately. Join the server to watch updates
arrive: <https://discord.gg/6YUu2xNtj9>.

## 13. Runs on ILMU

![Runs on ILMU](img/13-runs-on-ilmu.png)

Every AI call in the running app, on screen: the last 50 calls with
model, tokens, estimated cost in RM, latency and the not-stored (no
capture) mark; per-model totals; the hosting region (Azure Malaysia
West). All read straight from the `ai_calls` table.

## 14. Phone — Today

![Phone Today](img/14-phone-today.png)

On a phone, the same Today screen under a top bar (Oratrice wordmark and
tagline) with five bottom tabs: Today, Inbox, Library, Ask, Calendar.
Install it as an app: Safari → Share → Add to Home Screen.

## 15. Phone — Ask

![Phone Ask](img/15-phone-ask.png)

Ask on the phone: the question, then the brief — quotes, source chips
and the two columns, sized for one hand. "Show me" chips work the same
way: the PDF opens at the passage.

## Updates

Updates (scheduled and "Send me an update now") post to the Oratrice
Discord server: <https://discord.gg/6YUu2xNtj9>. Join it to see the
messages arrive.

## What you can't try from the website

Two helpers run on the laptop, described in the
[README's folder-sync section](../../README.md#folder-sync-on-your-laptop):
`scripts/anv_sync.py` mirrors the library into real Windows folders (one
copy, hard links) and — with `--google` — pushes approved dates straight
into Google Calendar via `scripts/anv_calendar.py`.
