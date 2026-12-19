"""B-roll selection with Pixabay mocked: python tests/test_broll_pick.py"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reel import broll, edit
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_edit import fake_words, TEXTS

os.environ["PIXABAY_API_KEY"] = "test"
queries = []
def fake_search(q, per_page=30):
    queries.append(q)
    return [dict(id=1, duration=1, videos=dict(large=dict(url="u", width=3840, height=2160))),          # too short
            dict(id=2, duration=30, videos=dict(large=dict(url="u", width=1080, height=1920),            # portrait
                                                 medium=dict(url="u", width=720, height=1280))),
            dict(id=3 + len(queries), duration=30, pageURL="p", user="x",
                 videos=dict(large=dict(url="u", width=3840, height=2160), medium=dict(url="u", width=1920, height=1080),
                             small=dict(url="u", width=1280, height=720)))]
picked = []
broll.search = fake_search
broll.download = lambda h, r, log=print: picked.append((h["id"], r["width"], r["height"])) or f"/x/{h['id']}.mp4"
ok = True
for name, text in TEXTS.items():
    w = fake_words(text); queries.clear(); picked.clear()
    bite, caps, scut = edit.plan_edit(w)
    clips = broll.plan_broll(caps, w, bite["i0"], scut, bite["s0"], bite["s1"], log=lambda m: None)
    first_end = next(w[s[-1]]["e"] for s in edit.sentences(w) if s[-1] >= bite["i0"])
    print(f"{name}: queries {queries} picked {picked}")
    for a, b, f, cin in clips:
        cap = next(c for c in caps if abs(c["a"] - a) < 1e-6)
        print(f"   {a:.2f}-{b:.2f} over {cap['text']!r} in={cin}")
        if not (a >= first_end - 0.05 and b <= scut + 0.3): ok = False; print("   !! not a middle line")
    if any(p[1:] != (1920, 1080) for p in picked): ok = False; print("   !! rendition")
    if sum(b - a for a, b, *_ in clips) > 0.45 * (bite["s1"] - bite["s0"]) + 1e-6: ok = False; print("   !! too much")
os.environ.pop("PIXABAY_API_KEY")
assert broll.plan_broll([], [], 0, 0, 0, 0, log=lambda m: None) == []        # no key -> off
print("OK" if ok else "FAILED"); sys.exit(0 if ok else 1)
