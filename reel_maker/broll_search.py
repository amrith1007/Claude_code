"""Search Pixabay videos and download clips by hand (debug helper; --broll does this automatically).
Needs PIXABAY_API_KEY in the environment (never commit it).

  .venv/bin/python broll_search.py search "boxing training" "city crowd"
  .venv/bin/python broll_search.py get 52101 3630          # -> work/broll/<id>_<width>.mp4
"""
import json, os, sys, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from reel import broll  # noqa: E402

if not broll.key(): sys.exit("set PIXABAY_API_KEY")
if sys.argv[1] == "search":
    for q in sys.argv[2:]:
        hits = broll.search(q, per_page=12)
        print(f"\n== {q}: {len(hits)} hits")
        for h in hits:
            r = broll.best_rendition(h, 0)
            print(f"  id={h['id']} {h['duration']}s {'%dx%d' % (r['width'], r['height']) if r else '<1080p'} {h['tags'][:70]}")
elif sys.argv[1] == "get":
    for i in sys.argv[2:]:
        u = broll.API + "?" + urllib.parse.urlencode(dict(key=broll.key(), id=i))
        h = json.load(broll._get(u))["hits"][0]
        r = broll.best_rendition(h, 0) or h["videos"]["large"]
        print(broll.download(h, r), h["pageURL"])
