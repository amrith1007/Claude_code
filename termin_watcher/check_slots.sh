#!/usr/bin/env bash
# One-shot check of the Mannheim Standesamt (Namensänderung) calendar on tempus-termine.com.
# Prints one line and exits:
#   0 = FREE   (a calendar day is clickable)
#   1 = NONE   (calendar shown, no clickable day)
#   2 = BROKEN (page did not load or looks different; check by hand)
URL='https://tempus-termine.com/termine/index.php?anr=36&sna=T02b487c9f6c0ea190dbd09200f664a7d&action=open&page=tagesauswahl&tasks=8555&kuerzel=Nae_Unvoll&schlangen=27&standortrowid=579&standortanzahl=1'
html=$(curl -sS -L --max-time 40 -A 'Mozilla/5.0' "$URL") || { echo "BROKEN: download failed"; exit 2; }

# Calendar cells look like <td headers="montag122026" class="monat">7</td>.
cells=$(grep -oE '<td headers="[a-z]+[0-9]{5,6}"' <<<"$html" | wc -l)
if [ "$cells" -lt 20 ]; then
  echo "BROKEN: calendar not found (session link may have expired) - open the link by hand"
  exit 2
fi

# A bookable day is a calendar cell that contains a link.
# Month has no leading zero (montag12027 = Jan 2027, montag122026 = Dec 2026).
# The link may be wrapped in a <span>.
free=$(grep -oE '<td headers="[a-z]+[0-9]{5,6}"[^>]*>[[:space:]]*(<span[^>]*>[[:space:]]*)?<a[^>]*>[[:space:]]*(<span[^>]*>[[:space:]]*)?[0-9]{1,2}' <<<"$html" \
  | sed -E 's/.*headers="[a-z]+([0-9]{1,2})([0-9]{4})".*[^0-9]([0-9]{1,2})$/\3.\1.\2/' | paste -sd ' ')
if [ -n "$free" ]; then
  echo "FREE: $free"
  exit 0
fi
if grep -q '<td[^>]*>[[:space:]]*<a ' <<<"$html"; then
  echo "FREE: a calendar day is clickable (date not parsed)"
  exit 0
fi
echo "NONE: no free day in the calendar"
exit 1
