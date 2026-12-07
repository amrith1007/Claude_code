# Termin Watcher – Standesamt Namensänderung

Checks the tempus-termine.com booking page every few minutes and notifies you
when an appointment slot appears.

## Setup (once)

```bash
pip install playwright
python -m playwright install chromium
```

## Use

```bash
python termin_watcher.py --test-notify      # check notifications work
python termin_watcher.py --show --once      # watch one check in a visible browser
python termin_watcher.py                    # keep watching (every ~3 min)
```

Phone alerts (free): install the **ntfy** app, subscribe to a hard-to-guess
topic, then run:

```bash
python termin_watcher.py --ntfy my-secret-topic-k7x9q2
```

Telegram: set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` environment variables.

## Notes

- `last_check.png` shows what the script saw on its last check;
  `SLOT_FOUND.png` is saved when slots are detected.
- If it keeps printing "unclear", run with `--debug --show` and look at
  `last_check.png` / `last_check.html`. You may need to add the site's exact
  "no appointments" sentence to `NO_SLOT_PHRASES` in the script.
- The `sna=` part of the link is a session id that may expire; the script then
  tries to start over from the office page.
- The script doesn't book anything for you. Book manually as soon as you get an alert.
- Keep the interval reasonable (≥ 2 min) to stay polite to the booking server.
