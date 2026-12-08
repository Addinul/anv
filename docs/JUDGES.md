# Oratrice — a judge's guide

You do not need to be a lawyer to judge this. This guide gives you the
two minutes of legal background, then a tour you can follow on the live
site: <https://anv-app.azurewebsites.net>.

The product was called **ANV** while it was being built, so the code, the
URL and the older commits still say "anv". It is one product: Oratrice.

- [User manual with screenshots](manual/README.md)
- [README](../README.md)

## Two minutes of legal background

A **judgment** is a court's written decision and its reasons. A
**citation** identifies it exactly: in `[2019] 1 MLJ 123`, "2019" is the
year, "1 MLJ" the report (Malayan Law Journal), "123" the page. A
**pinpoint** is the exact place inside the judgment — a paragraph like
`[16]` or a page — so anyone can check the quote in seconds. A
**hearing notice** tells the lawyer when his case is next in court.
Lawyers argue by quoting judgments, and a lawyer who cites a case that
does not exist — something general chatbots are known to invent — can be
reported to the court. That is the problem Oratrice is built to solve:
it only quotes from the lawyer's own files.

## Getting in

Open the [live app](https://anv-app.azurewebsites.net). The landing page
has an EN / BM toggle at the top. Press **Try the demo** — no password.
**Sign in** is the real lawyer's private, password-protected workspace;
judges don't need it. The demo workspace you enter is shared by everyone
and holds public Malaysian judgments plus fictional client files, so
anything you (or another judge) do there is visible to the next visitor.

On a phone the app uses bottom tabs; on a computer a sidebar.

## A tour, screen by screen

### Today

**Do this:** after **Try the demo**, you land on Today. Look at the
"Next up" card, the three count tiles (new files, this week, to approve)
and the list of new files.
**Look for:** each new file shows a one-line summary.
**Why it matters:** a solo lawyer's day starts with "what's happening
today" — not with a folder hunt.

### Inbox (upload)

**Do this:** tap **Inbox**, then **Upload**, and choose a sample file
from [`docs/manual/samples/`](manual/samples/) (all fictional — see
"Try it with your own upload" below).
**Look for:** the file appears with a "Reading…" state, then with a type
(judgment / letter / notice), a summary and tags.
**Why it matters:** filing a document is one tap, not an evening of
folder-filing by hand.

### Library

**Do this:** tap **Library** and use the filters: pick a topic, a court,
a year, a language.
**Look for:** the list narrows as you combine filters; each card shows
its summary and tags.
**Why it matters:** 28 mixed judgments and letters become a filing
cabinet you can slice by law area, court, year or language.

### Ask (research)

**Do this:** tap **Ask** and type:

> `can bail be granted for a non-bailable offence?`

then press Enter. Wait for the brief.
**Look for:** every point has a quote and a grey pill with the case and
the pinpoint. Tap **Show me**: the PDF opens at that exact passage, with
the passage highlighted. The brief also shows "From your library: N
matching files", a Landmark line and a Most recent line — all counted
from the database, not guessed.
**Why it matters:** this is the heart of the product — a brief the lawyer
can put in a submission, where every sentence is checkable.

**One in Bahasa Malaysia** (the judgments are really in BM):

> `prinsip jaminan tidak boleh menghukum`

(the principle that bail is not a punishment). The brief answers in the
same language, with BM cases such as *Pendakwa Raya v Zhou Qiang* and
*Pendakwa Raya v Cheng Dee Wen* quoted at their paragraphs.

**One that should find nothing** (no trusts or strata files in the demo):

> `who pays for tree maintenance in a strata scheme`

The brief comes back with no points and no columns — no invented cases.

**Also good:** `passport surrender as a bail condition` and
`when can a default judgment be set aside`.

### File card

**Do this:** from the Library or the Ask brief, tap any judgment's name.
**Look for:** the AI summary labelled "check it against the judgment"
with the publisher's headnote below it — two versions of the same
summary so the AI can be checked; the "Authority for" section (what this
case decides) and "Cited in / Cited by" (which of your cases cite it);
**Show me** chips that open the PDF at the quote.
**Look for (letters and notices):** open a fictional letter, e.g.
`Letter - bail hearing PP v Ahmad Fiksyen`. The card shows its summary
and the dates found in it, waiting for your OK.
**Why it matters:** the file card is where the lawyer checks his library
— and where the AI is invited to be checked.

### Calendar

**Do this:** tap **Calendar**. Under "Needs your OK" you'll find the
dates Oratrice read out of the demo's hearing notice and letters. On a
card, choose **OK**, **Set another date** (pick a day in the panel that
opens) or **Ignore**.
**Look for:** the card moves from "Needs your OK" to "Coming up" only
after you OK it; the confirmed card offers **Add to Google Calendar**
and the page has an .ics feed link.
**Why it matters:** nothing reaches the calendar until the lawyer says
so — the AI proposes, the lawyer decides.
**Reset after trying:** press **Reset the demo dates** (see "Shared demo
etiquette" below).

### Update

**Do this:** tap **Update** for a preview of the daily digest, then see
"See the update in Discord" below.
**Look for:** a preview of what would be sent, and the
**Send me an update now** button.
**Why it matters:** the lawyer doesn't have to open the app to know what
arrived — the update comes to him.

### Runs on ILMU

**Do this:** tap **Runs on ILMU**.
**Look for:** the last 50 AI calls, each with its model
(ilmu-glm-5.3, ilmu-mini-v3.3, bge-reranker…), token count, estimated
cost in RM and the hosting region (Malaysia West), plus per-model
totals — all read straight from the `ai_calls` table.
**Why it matters:** transparency — every AI call in the running app is
on ILMU models and is logged on screen.

## Try it with your own upload

The four files in [`docs/manual/samples/`](manual/samples/) are
**fictional demo documents** (each says so on its first line). On
**Inbox → Upload**, try each:

| File | What should happen |
|---|---|
| `notice-of-hearing-17-dec.pdf` | Read as a hearing notice; its date lands on **Calendar** waiting for your OK. |
| `solicitors-letter-18-dec.pdf` | Read as a solicitors' letter; its date also waits on **Calendar**. |
| `client-email-moves-meeting-15-dec.pdf` | Read as a client email; it moves a proposed meeting to the new date. |
| `receipt-not-legal.pdf` | Flagged "not a legal document" and skipped — no fake date, no fake summary. |

Upload one, then open **Calendar** to see its date waiting for your OK.
Press **Reset the demo dates** when you leave.

## See the update in Discord

1. Join the Oratrice Discord server: <https://discord.gg/6YUu2xNtj9>.
2. On the **Update** page, press **Send me an update now**.
3. Watch the message arrive in the Discord channel a few seconds later.

The scheduled updates (8:30am, 12:30pm, 5:30pm Malaysia time) post to the
same server.

## Shared demo etiquette

Other judges are using the same demo workspace at the same time. Anything
uploaded is visible to the next visitor, and dates that were already OK'd
may be sitting in "Coming up". When you finish playing with Calendar,
press **Reset the demo dates** at the bottom of the Calendar page so the
next judge starts from the same state.

## What you can't try from the website

Two parts run on the lawyer's own laptop and can't be tried from the
browser:

- **Folder sync** — `scripts/anv_sync.py` mirrors the library into real
  Windows folders (`Criminal Law & Procedure`, `By court`, `By year`…),
  with one stored copy of each PDF and hard links everywhere else, so the
  tree costs no extra disk. See the
  [folder sync section of the README](../README.md#folder-sync-on-your-laptop).
- **Google Calendar push** — with `--google`, the same helper pushes
  approved (OK'd) events straight into Google Calendar from the laptop.
  See the same README section.

## Where the AI is checked

Three places, by design:

- the **Runs on ILMU** page — every call, its model, tokens, cost and
  region;
- the **AI summary** on each judgment, labelled "check it against the
  judgment", with the publisher's own headnote shown next to it;
- the **dates** that only enter the calendar after the lawyer's OK.
