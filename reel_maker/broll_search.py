"""Search Pixabay videos and download clips for B-roll.
Needs a Pixabay API key in the PIXABAY_API_KEY environment variable (never commit it).

  python broll_search.py search "boxing training" "city crowd"     # list hits (id, length, size, tags)
  python broll_search.py get 52101 3630                             # download to work/broll/<id>.mp4
"""
import json, os, sys, urllib.parse, urllib.request

D = os.environ.get("REEL_WORK", os.path.join(os.path.dirname(os.path.abspath(__file__)), "work"))
KEY = os.environ.get("PIXABAY_API_KEY") or sys.exit("set PIXABAY_API_KEY")
UA = {"User-Agent": "curl/8.5.0"}          # Pixabay rejects Python's default user agent

def api(**q):
    u = "https://pixabay.com/api/videos/?" + urllib.parse.urlencode(dict(key=KEY, safesearch="true", **q))
    return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30))

if sys.argv[1] == "search":
    for q in sys.argv[2:]:
        d = api(q=q, per_page=12, order="popular")
        print(f"\n== {q}: {d['totalHits']} hits")
        for h in d["hits"]:
            m = h["videos"]["medium"]
            print(f"  id={h['id']} {h['duration']}s {m['width']}x{m['height']} {h['tags'][:70]}")
elif sys.argv[1] == "get":
    os.makedirs(f"{D}/broll", exist_ok=True)
    for i in sys.argv[2:]:
        h = api(id=i)["hits"][0]; v = h["videos"]
        c = v["large"] if v["large"].get("url") and v["large"]["width"] <= 1920 else v["medium"]
        data = urllib.request.urlopen(urllib.request.Request(c["url"], headers=UA), timeout=120).read()
        open(f"{D}/broll/{i}.mp4", "wb").write(data)
        print(f"{i}: {c['width']}x{c['height']} {len(data)//1024} KB  by {h['user']}  {h['pageURL']}")
