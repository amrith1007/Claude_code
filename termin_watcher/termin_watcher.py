#!/usr/bin/env python3
"""
Watch a tempus-termine.com booking page (e.g. Standesamt "Namensänderung")
and notify you as soon as an appointment slot shows up.

How it works
------------
Every few minutes it opens the booking page in a headless browser (a fresh
session each time, so expired session tokens are not a problem), reads the
calendar, and decides whether any day is bookable. When slots appear it:
  * prints a big message and beeps,
  * shows a desktop notification (Windows / macOS / Linux),
  * optionally sends a push to your phone via ntfy.sh and/or Telegram,
  * saves a screenshot so you can see what it saw.

It notifies once when slots appear, and again only after they had
disappeared and come back (no spam every few minutes).

Setup
-----
    pip install playwright
    python -m playwright install chromium

Run
---
    python termin_watcher.py                    # check every 3 minutes
    python termin_watcher.py --interval 120     # every 2 minutes
    python termin_watcher.py --once             # single check (for cron/Task Scheduler)
    python termin_watcher.py --show             # watch the browser do it

Phone push (optional, free, no account):
    1. Install the "ntfy" app, subscribe to a hard-to-guess topic name,
       e.g. "namensaenderung-k7x9q2".
    2. python termin_watcher.py --ntfy namensaenderung-k7x9q2

Telegram (optional): set env vars TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID.
"""

import argparse
import datetime as dt
import os
import platform
import random
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

# The link you were given. The "sna=..." part is a session id; if the site
# rejects it, the script falls back to START_URL and walks through the steps.
BOOKING_URL = (
    "https://tempus-termine.com/termine/index.php?anr=36"
    "&sna=T02b487c9f6c0ea190dbd09200f664a7d&action=open&page=tagesauswahl"
    "&tasks=8555&kuerzel=Nae_Unvoll&schlangen=27&standortrowid=579&standortanzahl=1"
)
START_URL = "https://tempus-termine.com/termine/index.php?anr=36"
SERVICE_KEYWORD = "Namens"  # text of the service to pick if we have to start over

# Phrases the site shows when nothing is free (lower-case, matched as substrings).
NO_SLOT_PHRASES = [
    "keine freien termine",
    "keine termine verfügbar",
    "keine termine verfuegbar",
    "derzeit keine termine",
    "leider keine termine",
    "keine freien zeiten",
    "sind keine termine",
    "ausgebucht",
    "no appointments available",
]
# Phrases that mean our session link is dead.
SESSION_ERROR_PHRASES = ["sitzung", "session", "abgelaufen", "ungültig", "expired"]

HERE = Path(__file__).resolve().parent
SNAPSHOT = HERE / "last_check.png"
HIT_SNAPSHOT = HERE / "SLOT_FOUND.png"


# --------------------------------------------------------------------------- #
# Notifications
# --------------------------------------------------------------------------- #
def desktop_notify(title: str, msg: str) -> None:
    system = platform.system()
    try:
        if system == "Darwin":
            subprocess.run(
                ["osascript", "-e",
                 f'display notification "{msg}" with title "{title}" sound name "Glass"'],
                check=False)
        elif system == "Windows":
            ps = (
                "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
                "$t=[Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
                f"$t.GetElementsByTagName('text')[0].AppendChild($t.CreateTextNode('{title}')) > $null;"
                f"$t.GetElementsByTagName('text')[1].AppendChild($t.CreateTextNode('{msg}')) > $null;"
                "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Termin Watcher').Show([Windows.UI.Notifications.ToastNotification]::new($t));"
            )
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=False)
        else:
            subprocess.run(["notify-send", "-u", "critical", title, msg], check=False)
    except Exception as e:  # notification is best effort
        print(f"  (desktop notification failed: {e})")


def beep(times: int = 5) -> None:
    for _ in range(times):
        if platform.system() == "Windows":
            import winsound
            winsound.Beep(1000, 400)
        else:
            sys.stdout.write("\a")
            sys.stdout.flush()
            time.sleep(0.4)


def ntfy_notify(topic: str, title: str, msg: str, click_url: str) -> None:
    try:
        req = urllib.request.Request(
            f"https://ntfy.sh/{topic}",
            data=msg.encode("utf-8"),
            headers={"Title": title.encode("ascii", "ignore").decode(),
                     "Priority": "urgent", "Tags": "calendar,rotating_light",
                     "Click": click_url})
        urllib.request.urlopen(req, timeout=15)
    except Exception as e:
        print(f"  (ntfy push failed: {e})")


def telegram_notify(msg: str) -> None:
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        return
    try:
        data = urllib.parse.urlencode({"chat_id": chat, "text": msg}).encode()
        urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage",
                               data=data, timeout=15)
    except Exception as e:
        print(f"  (telegram push failed: {e})")


def notify_all(args, title: str, msg: str) -> None:
    print("\n" + "!" * 60 + f"\n  {title}\n  {msg}\n" + "!" * 60 + "\n")
    desktop_notify(title, msg)
    if args.ntfy:
        ntfy_notify(args.ntfy, title, msg, START_URL)
    telegram_notify(f"{title}\n{msg}\n{START_URL}")
    beep()


# --------------------------------------------------------------------------- #
# Page inspection
# --------------------------------------------------------------------------- #
def find_bookable_days(page) -> list[str]:
    """Return labels of calendar days that look clickable/bookable."""
    found = page.evaluate(r"""
    () => {
      const out = new Set();
      const isDay = t => /^\s*\d{1,2}\.?\s*$/.test(t) ||
                         /\d{1,2}\.\d{1,2}\.(\d{2,4})?/.test(t);
      // 1) links/buttons whose href/onclick leads to the time-slot step
      document.querySelectorAll('a, button, input[type=submit], td[onclick]').forEach(el => {
        const href = (el.getAttribute('href') || '') + ' ' +
                     (el.getAttribute('onclick') || '') + ' ' +
                     (el.getAttribute('formaction') || '');
        const text = (el.innerText || el.value || '').trim();
        const cls  = (el.className || '').toString().toLowerCase();
        if (/terminauswahl|zeitauswahl|uhrzeit|datum=|day=|tag=/i.test(href) && isDay(text))
          out.add(text);
        else if (/(^|\s)(frei|free|available|buchbar|bookable)(\s|$)/.test(cls) && isDay(text))
          out.add(text);
      });
      // 2) calendar cells marked free by class, title or colour legend
      document.querySelectorAll('td, div, span').forEach(el => {
        const cls = (el.className || '').toString().toLowerCase();
        const title = (el.getAttribute('title') || '').toLowerCase();
        const text = (el.innerText || '').trim();
        if (!isDay(text)) return;
        if (/nicht|not|un|belegt|voll|disabled|inactive|past/.test(cls + ' ' + title)) return;
        if (/(^|[\s_-])(frei|free|available|buchbar|bookable|open)([\s_-]|$)/.test(cls) ||
            /frei|verfügbar|available/.test(title))
          if (el.querySelector('a') || el.onclick || el.closest('a') || /frei|free/.test(cls))
            out.add(text);
      });
      return Array.from(out);
    }
    """)
    return found


def check_once(args) -> str:
    """Return 'available', 'none' or 'unknown'."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not args.show)
        ctx = browser.new_context(locale="de-DE",
                                  user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                              "AppleWebKit/537.36 (KHTML, like Gecko) "
                                              "Chrome/124.0 Safari/537.36"))
        page = ctx.new_page()
        try:
            page.goto(args.url, wait_until="networkidle", timeout=45000)
            text = page.inner_text("body").lower()

            # If the session link is dead, start from the office page and pick the service.
            if any(s in text for s in SESSION_ERROR_PHRASES) and "tagesauswahl" not in page.url:
                print("  session link rejected -> starting from the office page")
                navigate_from_start(page)
                text = page.inner_text("body").lower()

            page.screenshot(path=str(SNAPSHOT), full_page=True)

            days = find_bookable_days(page)
            no_slot_msg = next((s for s in NO_SLOT_PHRASES if s in text), None)

            if days:
                page.screenshot(path=str(HIT_SNAPSHOT), full_page=True)
                return "available:" + ", ".join(days[:15])
            if no_slot_msg:
                return "none"
            if args.debug:
                (HERE / "last_check.html").write_text(page.content(), encoding="utf-8")
            return "unknown"
        finally:
            browser.close()


def navigate_from_start(page) -> None:
    """Best-effort walk: open office page, choose the Namensänderung service, go on."""
    page.goto(START_URL, wait_until="networkidle", timeout=45000)
    cand = page.get_by_text(re.compile(SERVICE_KEYWORD, re.I)).first
    cand.click(timeout=10000)
    page.wait_for_load_state("networkidle")
    # some flows ask for a count (select/input) then a "weiter" button
    for sel in ["select", "input[type=number]"]:
        loc = page.locator(sel).first
        if loc.count():
            try:
                if sel == "select":
                    loc.select_option(index=1)
                else:
                    loc.fill("1")
            except Exception:
                pass
    for label in ["Weiter", "weiter", "Termin suchen", "Termine anzeigen", "Auswählen"]:
        btn = page.get_by_role("button", name=re.compile(label, re.I))
        if not btn.count():
            btn = page.get_by_role("link", name=re.compile(label, re.I))
        if btn.count():
            btn.first.click()
            page.wait_for_load_state("networkidle")
            break


# --------------------------------------------------------------------------- #
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default=BOOKING_URL, help="booking page to watch")
    ap.add_argument("--interval", type=int, default=180, help="seconds between checks (default 180)")
    ap.add_argument("--once", action="store_true", help="check once and exit (exit code 0 = slot found)")
    ap.add_argument("--ntfy", metavar="TOPIC", help="ntfy.sh topic for phone push")
    ap.add_argument("--show", action="store_true", help="show the browser window")
    ap.add_argument("--debug", action="store_true", help="save HTML when result is unclear")
    ap.add_argument("--test-notify", action="store_true", help="send a test notification and exit")
    args = ap.parse_args()

    if args.test_notify:
        notify_all(args, "Termin Watcher test", "Notifications work!")
        return

    print(f"Watching {args.url}\nEvery {args.interval}s. Ctrl+C to stop.\n")
    was_available = False
    unknown_streak = 0
    while True:
        now = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            result = check_once(args)
        except Exception as e:
            result = f"error: {e.__class__.__name__}: {str(e)[:150]}"

        if result.startswith("available"):
            days = result.split(":", 1)[1]
            print(f"[{now}] SLOTS FOUND: {days}")
            if not was_available:
                notify_all(args, "Standesamt: Termin frei!",
                           f"Namensänderung - freie Tage: {days}. Schnell buchen!")
            was_available = True
            unknown_streak = 0
            if args.once:
                sys.exit(0)
        elif result == "none":
            print(f"[{now}] no slots")
            was_available = False
            unknown_streak = 0
        else:
            unknown_streak += 1
            print(f"[{now}] unclear ({result}) - see {SNAPSHOT.name}")
            if unknown_streak == 5:
                notify_all(args, "Termin Watcher: check page",
                           "Page looks different than expected 5x in a row. "
                           "Open last_check.png - maybe slots, maybe an error.")

        if args.once:
            sys.exit(1)
        time.sleep(args.interval + random.randint(0, 30))  # jitter, be polite


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
