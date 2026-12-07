"""Capture the user-manual screenshots from the live demo (docs task, 8 Dec).

Read-only on the live site: enters through the landing gate's
"Try the demo", visits each screen, waits for the loaders to finish and
saves PNGs into docs/manual/img/ at 1280x800 (desktop) and 390x844
(phone). It NEVER presses OK, Set another date, Ignore, Reset, Upload,
Send me an update now or Sign in; panels that need interaction are
opened without submitting (clicks that only open a panel, never submit).

Usage:
    .venv/Scripts/python scripts/capture_manual.py [--url URL]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
IMG = ROOT / "docs" / "manual" / "img"

DESKTOP = {"width": 1280, "height": 800}
PHONE = {"width": 390, "height": 844}

# every shot waits out the app's own loaders first (see wait_idle below)
WAIT_AFTER_LOAD = 2.0


def wait_idle(page) -> None:
    """Let the skeleton screens and quill loaders finish: wait for the
    loading markers to go, then a fixed settle delay."""
    page.wait_for_load_state("networkidle")
    for marker in ("#loader", ".skel", ".spinner"):
        try:
            page.wait_for_selector(
                marker, state="detached", timeout=15000)
        except Exception:
            pass  # the marker may simply never appear on this screen
    page.wait_for_timeout(int(WAIT_AFTER_LOAD * 1000))


def enter_demo(page, url: str) -> None:
    """Landing gate -> Try the demo. Read-only choice, no password."""
    page.goto(url)
    wait_idle(page)
    page.click("text=Try the demo")
    # the gate fades and the app reloads into the demo workspace
    wait_idle(page)
    page.wait_for_selector("#screen", timeout=30000)
    wait_idle(page)


def shot(page, name: str) -> Path:
    out = IMG / f"{name}.png"
    page.screenshot(path=str(out), full_page=False)
    print(f"saved {out.name} ({out.stat().st_size // 1024} KB)")
    return out


def capture(browser, url: str, viewport: dict, names: list[str]) -> None:
    ctx = browser.new_context(viewport=viewport, device_scale_factor=2)
    page = ctx.new_page()
    enter_demo(page, url)

    # 01/14: the landing gate itself (back out first: fresh context var)
    # -- captured before entering, see run(); here we are already inside.

    if "01-landing" in names:
        # revisit the gate in a fresh context-free tab
        p2 = ctx.new_page()
        p2.goto(url)
        wait_idle(p2)
        shot(p2, "01-landing")
        p2.close()

    if "02-today" in names:
        page.goto(url + "#/today"); wait_idle(page); shot(page, "02-today")

    if "03-new-since" in names:
        page.goto(url + "#/new"); wait_idle(page); shot(page, "03-new-since")

    if "04-inbox-upload" in names:
        page.goto(url + "#/inbox"); wait_idle(page)
        # open the upload panel WITHOUT choosing a file
        btn = page.query_selector("text=Upload")
        if btn:
            btn.click()
            page.wait_for_timeout(1500)
        shot(page, "04-inbox-upload")

    if "05-library-filters" in names:
        page.goto(url + "#/library"); wait_idle(page)
        # open the filter row (a toggle, not a submit)
        flt = page.query_selector("text=Filters")
        if flt:
            flt.click(); page.wait_for_timeout(1200)
        shot(page, "05-library-filters")

    if "06-ask-brief" in names:
        q = "can bail be granted for a non-bailable offence?"
        page.goto(url + f"#/research?q={q}")
        # the brief takes an AI call: wait for the brief cards
        try:
            page.wait_for_selector(".prop .card, .columns .card",
                                   timeout=90000)
        except Exception:
            pass
        wait_idle(page)
        shot(page, "06-ask-brief")

    if "07-show-me-pdf" in names:
        # from the brief: tap the first source chip (opens the PDF viewer;
        # read-only navigation, no state change)
        chip = page.query_selector(".srcchip")
        if chip:
            chip.click()
            try:
                page.wait_for_selector("embed, iframe, object, canvas, "
                                       ".pdf, #viewer", timeout=30000)
            except Exception:
                pass
            wait_idle(page)
        shot(page, "07-show-me-pdf")

    if "08-file-card-judgment" in names:
        page.goto(url + "#/library"); wait_idle(page)
        link = page.query_selector("a[href^='#/doc/']")
        if link:
            link.click()
            wait_idle(page)
        shot(page, "08-file-card-judgment")

    if "09-file-card-letter" in names:
        # a fictional client letter seeded in the demo
        page.goto(url + "#/library"); wait_idle(page)
        letter = page.query_selector("text=Letter -")
        if letter:
            letter.click(); wait_idle(page)
        shot(page, "09-file-card-letter")

    if "10-calendar-needs-ok" in names:
        page.goto(url + "#/agenda"); wait_idle(page)
        shot(page, "10-calendar-needs-ok")

    if "11-set-another-date" in names:
        page.goto(url + "#/agenda"); wait_idle(page)
        resched = page.query_selector("text=Set another")
        if resched:
            resched.click()   # opens the picker; we do NOT pick a date
            page.wait_for_timeout(1500)
        shot(page, "11-set-another-date")

    if "12-update-discord" in names:
        page.goto(url + "#/update"); wait_idle(page)
        # the panel/preview is on the page; the send button is NOT pressed
        shot(page, "12-update-discord")

    if "13-runs-on-ilmu" in names:
        page.goto(url + "#/ilmu"); wait_idle(page)
        shot(page, "13-runs-on-ilmu")

    if "14-phone-today" in names:
        page.goto(url + "#/today"); wait_idle(page)
        shot(page, "14-phone-today")

    if "15-phone-ask" in names:
        q = "passport surrender as a bail condition"
        page.goto(url + f"#/research?q={q}")
        try:
            page.wait_for_selector(".prop .card, .columns .card",
                                   timeout=90000)
        except Exception:
            pass
        wait_idle(page)
        shot(page, "15-phone-ask")

    ctx.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="https://anv-app.azurewebsites.net")
    args = ap.parse_args()

    IMG.mkdir(parents=True, exist_ok=True)

    desktop_shots = ["01-landing", "02-today", "03-new-since",
                     "04-inbox-upload", "05-library-filters", "06-ask-brief",
                     "07-show-me-pdf", "08-file-card-judgment",
                     "09-file-card-letter", "10-calendar-needs-ok",
                     "11-set-another-date", "12-update-discord",
                     "13-runs-on-ilmu"]
    phone_shots = ["14-phone-today", "15-phone-ask"]

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        print("== desktop 1280x800 ==")
        capture(browser, args.url, DESKTOP, desktop_shots)
        print("== phone 390x844 ==")
        capture(browser, args.url, PHONE, phone_shots)
        browser.close()
    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
