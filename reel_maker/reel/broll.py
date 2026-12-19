"""Automatic B-roll from Pixabay.

Picks lines from the middle of the soundbite (not the opening hook, not the payoff after the
close-up cut), turns each into a visual search ("people" -> "city crowd"), and downloads a
landscape clip of at least 1920x1080. Needs PIXABAY_API_KEY in the environment; without it
B-roll is simply skipped. The key is only ever sent to pixabay.com and never printed.
"""
import json, os, re, urllib.error, urllib.parse, urllib.request
from . import config
from .edit import STOP, bare

UA = {"User-Agent": "curl/8.5.0"}          # Pixabay 403s Python's default user agent
API = "https://pixabay.com/api/videos/"

# abstract words -> something a camera can film
VISUAL = {
    "people": "city crowd walking", "crowd": "city crowd walking", "everyone": "city crowd walking",
    "everybody": "city crowd walking", "others": "city crowd walking", "world": "earth from space",
    "consistent": "alarm clock morning", "consistency": "alarm clock morning", "discipline": "alarm clock morning",
    "habit": "alarm clock morning", "habits": "alarm clock morning", "morning": "sunrise city",
    "determined": "boxer training", "determination": "boxer training", "fight": "boxer training",
    "strong": "weightlifting gym", "strength": "weightlifting gym", "work": "hard work sweat gym",
    "working": "hard work sweat gym", "effort": "hard work sweat gym", "grind": "hard work sweat gym",
    "train": "athlete training", "training": "athlete training", "practice": "athlete training",
    "successful": "mountain summit success", "success": "mountain summit success", "win": "winner finish line",
    "winning": "winner finish line", "goal": "mountain summit", "goals": "mountain summit",
    "dream": "night sky stars", "dreams": "night sky stars", "money": "money cash", "rich": "money cash",
    "business": "office business meeting", "job": "office business", "time": "clock time lapse",
    "fear": "dark storm clouds", "afraid": "dark storm clouds", "fail": "rain window", "failure": "rain window",
    "pain": "athlete exhausted", "focus": "focus concentration", "think": "thinking person",
    "mind": "thinking person", "learn": "books library", "learning": "books library", "read": "books library",
    "journey": "road trip highway", "road": "road trip highway", "future": "city skyline time lapse",
    "growth": "plant growing time lapse", "grow": "plant growing time lapse", "life": "city life time lapse",
    "family": "family together", "love": "couple sunset", "run": "runner running", "running": "runner running",
    "climb": "mountain climbing", "start": "starting line race", "started": "starting line race",
    "special": "spotlight stage", "scared": "dark storm clouds", "confidence": "confident woman walking city",
    "confident": "confident woman walking city", "ready": "sprinter starting blocks", "luck": "dice rolling",
    "day": "sunrise city time lapse", "days": "sunrise city time lapse", "save": "piggy bank coins",
    "saving": "piggy bank coins", "spend": "shopping bags", "invest": "stock market chart",
    "investing": "stock market chart", "health": "healthy food", "body": "athlete training", "alone": "person alone",
    "lonely": "person alone", "change": "seasons changing time lapse", "patience": "sand hourglass",
    "wait": "sand hourglass", "home": "cozy home", "city": "city aerial", "nature": "forest aerial",
}
# words that are not worth a stock-footage search on their own
VAGUE = set("""ready sure able feel feels felt think thinks know knows want wants need needs make makes take takes
give gives tell tells said says going thing things something anything everything nothing single every ever even
still much many always never today anyway really actually gonna wanna yeah okay true people's admire""".split())


def key():
    return os.environ.get("PIXABAY_API_KEY", "").strip() or None


def _redact(msg):
    k = key()
    return str(msg).replace(k, "***") if k else str(msg)


def _get(url, timeout=30):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout)


def search(q, per_page=30):
    u = API + "?" + urllib.parse.urlencode(dict(key=key(), q=q, safesearch="true", per_page=per_page, order="popular"))
    try:
        return json.load(_get(u))["hits"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(_redact(f"Pixabay search failed: HTTP {e.code}")) from None
    except Exception as e:
        raise RuntimeError(_redact(f"Pixabay search failed: {e}")) from None


def best_rendition(hit, need_s):
    """The smallest landscape rendition that is at least 1920x1080, or None."""
    if hit.get("duration", 0) < need_s: return None
    ok = [v for v in hit["videos"].values()
          if v.get("url") and v.get("width", 0) >= 1920 and v.get("height", 0) >= 1080 and v["width"] > v["height"]]
    return min(ok, key=lambda v: v["width"] * v["height"]) if ok else None


def download(hit, rend, log=print):
    d = os.path.join(config.WORK, "broll"); os.makedirs(d, exist_ok=True)
    f = os.path.join(d, f"{hit['id']}_{rend['width']}.mp4")
    if not os.path.exists(f) or os.path.getsize(f) < 10000:
        data = _get(rend["url"], timeout=180).read()
        open(f + ".part", "wb").write(data); os.replace(f + ".part", f)
        log(f"  downloaded Pixabay {hit['id']} {rend['width']}x{rend['height']} by {hit.get('user')} ({len(data) // 1024} KB)")
    return f


def query_for(text):
    """A visual search for a caption line, or None. Mapped concept words win; else content nouns."""
    ws = [re.sub(r"[^\w']", "", w).lower() for w in text.split()]
    for w in ws:
        if w in VISUAL: return VISUAL[w], 2
    content = [w for w in ws if w not in STOP and w not in VAGUE and "'" not in w and len(w) >= 4
               and not w.endswith(("ly", "ed", "ing"))]
    if content:
        return max(content, key=len), 1
    return None


def plan_broll(caps, words, i0, scut, s0, s1, max_clips=3, log=print):
    """Choose captions to cover and fetch a clip for each.
    Returns [(a, b, clip_path, clip_in), ...] in source time (same format as v11's BROLL)."""
    if not key():
        log("B-roll skipped: PIXABAY_API_KEY is not set")
        return []
    from .edit import sentences
    first_sent_end = None
    for s in sentences(words):
        if s[-1] >= i0:
            first_sent_end = words[s[-1]]["e"]; break
    picks = []
    for j, c in enumerate(caps):
        if c["kind"] == "tex": continue
        if c["a"] < (first_sent_end or s0) - 0.05 or c["b"] > scut + 0.05: continue    # middle only
        if c["b"] - c["a"] < 0.9: continue
        q = query_for(c["text"])
        if q: picks.append((q[1], c["b"] - c["a"], j, q[0]))
    picks.sort(key=lambda p: (-p[0], -p[1]))
    budget = 0.45 * (s1 - s0)
    used_ids, out, total = set(), [], 0.0
    for _, dur, j, q in picks:
        if len(out) >= max_clips or total + dur > budget: continue
        c = caps[j]
        b = caps[j + 1]["a"] if j + 1 < len(caps) else c["b"]
        span = b - c["a"]
        try:
            hits = search(q)
        except RuntimeError as e:
            log(str(e)); return out
        for h in hits:
            if h["id"] in used_ids: continue
            r = best_rendition(h, span + 1.5)
            if not r: continue
            try:
                f = download(h, r, log)
            except Exception as e:
                log(_redact(f"  download failed: {e}")); continue
            cin = round(min(1.0, max(0.0, h["duration"] - span - 0.3)), 2)
            out.append((c["a"], round(b, 2), f, cin)); used_ids.add(h["id"]); total += span
            log(f"  B-roll over \"{c['text']}\": \"{q}\" -> Pixabay {h['id']} ({h.get('pageURL', '')})")
            break
        else:
            log(f"  no 1080p landscape clip for \"{q}\"")
    out.sort()
    return out
