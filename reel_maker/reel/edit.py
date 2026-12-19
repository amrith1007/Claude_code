"""The editing decisions that used to be typed in by hand: soundbite in/out (S0, S1), the
wide->close-up cut (SCUT) and the caption list (CAPS).

All times are seconds in the source (normalised clip). Words come from transcribe.py:
[{w, s, e}], with punctuation attached to the words.
"""
import re
from PIL import ImageFont
from . import config

LEAD_IN = 0.18           # S0 sits this far before the first word (v11: 0.62 vs 0.80)
TAIL = 0.30              # S1 sits this far after the last word ends
CAP_GAP = 0.04           # a caption ends this long before the next one starts (v11)
MAX_LINE_PX = 900        # phrase captions must stay on one line (wrap limit is 940)

STOP = set("""a an the to of and or but so if in on at for with by from as is are was were be been am
i you he she it we they me him her us them my your his its our their this that these those
do does did don't doesn't didn't have has had not no just very really can can't will would
should could must there here what who which when where why how all any some more most""".split())
DEPENDENT_START = set("""and but so because or also then which that this it they he she those these anyway
well um uh like plus however yeah okay ok right""".split())
FILLERS = {"um", "uh", "erm", "hmm", "uhm", "mm"}
CHATTER = re.compile(r"\b(welcome|channel|subscribe|comments?|hey guys|hi everyone|today i|link|below|"
                     r"video|episode|podcast|thanks for watching|let me know|follow)\b", re.I)
PUNCHY = re.compile(r"\b(not|don't|never|no|just|only|truth|most people|nobody|everyone|everybody|secret|"
                    r"real|always|every|success\w*|win\w*|fail\w*|stop|start|work|nothing)\b", re.I)
BREAK_BEFORE = {**{w: 1.5 for w in "at to and but or because if when that what who which so with without "
                                    "until unless than like for".split()},
                **{w: 0.8 for w in "is are was were about in on".split()}, "you": 0.5}
VERB_OBJ = set("tell tells told give gives gave show shows showed let lets make makes help helps ask asks asked "
               "thank thanks teach teaches taught pay pays get gets got send sends remind reminds".split())
NO_BREAK_AFTER = set("a an the to of my your his her their our its have has had don't can't won't will "
                     "would should could must be i you we they not very more most".split())
TRACK_WORDS = re.compile(r"\b(truth|most|people|never|nobody|everyone|real|secret|only|always|every|what|"
                         r"why|how|nothing|everything)\b", re.I)


def bare(w):
    return re.sub(r"[^\w']", "", w["w"]).lower()


def ends_sentence(w):
    return bool(re.search(r"[.!?…]['\"”’)]*$", w["w"]))


def sentences(words):
    out, cur = [], []
    for i, w in enumerate(words):
        cur.append(i)
        if ends_sentence(w):
            out.append(cur); cur = []
    if cur: out.append(cur)
    return out


# ------------------------------------------------------------------ soundbite
def _bounds(words, i0, i1):
    """S0, S1 for words i0..i1 inclusive, not reaching into neighbouring words."""
    s0 = words[i0]["s"] - LEAD_IN
    if i0 > 0: s0 = max(s0, words[i0 - 1]["e"] + 0.03)
    s1 = words[i1]["e"] + TAIL
    if i1 + 1 < len(words): s1 = min(s1, words[i1 + 1]["s"] - 0.05)
    return round(max(s0, 0.0), 2), round(s1, 2)


def score_bite(words, sents, a, b):
    """Higher is better: self-contained, punchy, quotable, ~15 s. Returns (score, reasons)."""
    idx = [i for s in sents[a:b + 1] for i in s]
    s0, s1 = _bounds(words, idx[0], idx[-1])
    dur = s1 - s0
    text = " ".join(words[i]["w"] for i in idx)
    sc, why = 0.0, []
    sc -= 0.35 * abs(dur - 15.0)
    if bare(words[idx[0]]) in DEPENDENT_START:
        sc -= 3; why.append("starts mid-thought")
    fill = sum(bare(words[i]) in FILLERS for i in idx)
    sc -= 1.5 * fill
    chat = sum(bool(CHATTER.search(" ".join(words[i]["w"] for i in s))) for s in sents[a:b + 1])
    sc -= 2.5 * chat
    lens = [len(s) for s in sents[a:b + 1]]
    sc += min(3, max(-3, (11 - sum(lens) / len(lens)) * 0.25))
    if lens[-1] <= 4 and len(lens) > 1:
        sc += 2.5; why.append("short payoff")
    elif lens[-1] <= 7:
        sc += 1
    sc += min(3.0, 0.4 * len(PUNCHY.findall(text)))
    if re.search(r"\b\w+, \w+,", text): sc += 1.5; why.append("list")
    if words[idx[-1]]["w"].endswith("?"): sc -= 1
    pauses = sum(words[i + 1]["s"] - words[i]["e"] > 1.5 for i in idx[:-1])
    sc -= pauses
    if idx[0] == 0 or words[idx[0]]["s"] - words[idx[0] - 1]["e"] > 0.3: sc += 0.5
    if idx[-1] == len(words) - 1 or words[idx[-1] + 1]["s"] - words[idx[-1]]["e"] > 0.3: sc += 0.5
    return sc, dict(s0=s0, s1=s1, dur=round(dur, 2), text=text, notes=why)


def pick_soundbite(words, lo=12.0, hi=18.0, start=None, end=None):
    """Best run of whole sentences lasting lo..hi s (widened if nothing fits).
    start/end (seconds) override: the bite is snapped to the words inside that range."""
    if not words:
        raise ValueError("no speech found in the video")
    if start is not None or end is not None:
        st = 0.0 if start is None else float(start); en = 1e9 if end is None else float(end)
        idx = [i for i, w in enumerate(words) if w["s"] >= st - 0.1 and w["e"] <= en + 0.1]
        if not idx:
            raise ValueError(f"no words between {st} and {en} s")
        s0, s1 = _bounds(words, idx[0], idx[-1])          # snapped to whole words, with the usual lead-in/tail
        return dict(s0=s0, s1=s1, i0=idx[0], i1=idx[-1], dur=round(s1 - s0, 2),
                    text=" ".join(words[i]["w"] for i in idx), notes=["manual range"], score=None)
    sents = sentences(words)
    for (L, Hh) in [(lo, hi), (lo - 3, hi + 4), (6, 30), (0, 1e9)]:
        best = None
        for a in range(len(sents)):
            for b in range(a, len(sents)):
                d = words[sents[b][-1]]["e"] - words[sents[a][0]]["s"]
                if d > Hh + 1: break
                if d < L - 0.5: continue
                sc, info = score_bite(words, sents, a, b)
                if best is None or sc > best[0]:
                    best = (sc, a, b, info)
        if best:
            sc, a, b, info = best
            return dict(info, i0=sents[a][0], i1=sents[b][-1], score=round(sc, 2))
    raise ValueError("could not find a soundbite")


# ------------------------------------------------------------------ captions
_font = None


def _ph_font():
    global _font
    if _font is None:
        _font = ImageFont.truetype(config.font_path("ExtraBold"), 74)
    return _font


def text_px(text):
    f = _ph_font()
    return sum(f.getlength(c) for c in text) - 3 * (len(text) - 1)


def _split_cost(ws, k):
    """Cost of splitting word list ws before index k (lower = more natural)."""
    a, b = ws[k - 1], ws[k]
    c = 0.3 * abs(k - (len(ws) - k))
    c -= BREAK_BEFORE.get(bare(b), 0.0)
    if bare(a) in NO_BREAK_AFTER: c += 2.0
    if bare(a) in VERB_OBJ: c += 2.5                     # "tells | you" splits a verb from its object
    if re.search(r"[,;:—–-]$", a["w"]): c -= 2.0
    gap = b["s"] - a["e"]
    if gap > 0.12: c -= min(2.0, gap * 6)
    return c


def _chunk(ws):
    """Split a run of words into phrase chunks of ~2-5 words that fit one line."""
    width = text_px(" ".join(w["w"] for w in ws))
    if len(ws) <= 4 and width <= MAX_LINE_PX:
        return [ws]
    cands = [(_split_cost(ws, k), k) for k in range(2, len(ws) - 1)] or [(0, len(ws) // 2)]
    cost, k = min(cands)
    must = len(ws) > 6 or width > MAX_LINE_PX
    if not must and cost > -1.0:
        return [ws]
    if len(ws) < 2:
        return [ws]
    return _chunk(ws[:k]) + _chunk(ws[k:])


def _list_items(ws):
    """Indices of one-word list items: 'Consistent, determined, and ...'."""
    items = set()
    for i, w in enumerate(ws):
        if not w["w"].endswith(",") or bare(w) in STOP: continue
        prev_ok = i == 0 or ws[i - 1]["w"].endswith(",")
        nxt = ws[i + 1] if i + 1 < len(ws) else None
        next_ok = nxt is not None and (bare(nxt) in ("and", "or") or (nxt["w"].endswith(",") and bare(nxt) not in STOP))
        if prev_ok and next_ok:
            items.add(i)
    # an item needs a sibling: two in a row, or one followed by "and/or"
    return {i for i in items if (i + 1 in items) or (i - 1 in items) or
            (i + 1 < len(ws) and bare(ws[i + 1]) in ("and", "or") and len(items) >= 1 and (i - 1 in items or i + 1 in items or len(items) > 1))}


def build_captions(words, i0, i1, s1):
    """CAPS for words i0..i1. Returns list of dict(kind, text, a, b, t=[word start times])."""
    sents = [[i for i in s if i0 <= i <= i1] for s in sentences(words)]
    sents = [s for s in sents if s]
    groups = []                                   # (kind, [word dicts])
    last = len(sents) - 1
    punch_used = False
    for si, s in enumerate(sents):
        ws = [words[i] for i in s]
        if si == last and len(sents) > 1 and len(ws) <= 3:
            for j, w in enumerate(ws):           # final short punch line: negative, word by word
                groups.append(("tex", [w]))
            continue
        if len(ws) == 1:
            groups.append(("big", ws)); continue
        items = _list_items(ws)
        runs, cur = [], []
        for j, w in enumerate(ws):
            if j in items:
                if cur: runs.append(("run", cur)); cur = []
                runs.append(("big", [w]))
            else:
                cur.append(w)
                gap_next = ws[j + 1]["s"] - w["e"] if j + 1 < len(ws) else 0
                if re.search(r"[,;:—–]$", w["w"]) or gap_next > 0.28:
                    runs.append(("run", cur)); cur = []
        if cur: runs.append(("run", cur))
        # emphatic last word ("... you don't have to be special.") -> big, once per reel
        if (not punch_used and si != last and runs and runs[-1][0] == "run" and len(runs[-1][1]) >= 4):
            lw = runs[-1][1][-1]
            if bare(lw) not in STOP and len(bare(lw)) >= 5 and not bare(lw).endswith("ing") and lw["e"] - lw["s"] >= 0.3:
                runs[-1] = ("run", runs[-1][1][:-1]); runs.append(("big", [lw])); punch_used = True
        for kind, r in runs:
            if kind == "big":
                groups.append(("big", r)); continue
            for ch in _chunk(r):
                groups.append(("phrase", ch))
    # merge stray one-word phrases into a neighbour phrase
    merged = []
    for kind, ws in groups:
        if kind == "phrase" and len(ws) == 1 and merged and merged[-1][0] == "phrase" \
                and text_px(" ".join(w["w"] for w in merged[-1][1] + ws)) <= MAX_LINE_PX \
                and not re.search(r"[.!?]$", merged[-1][1][-1]["w"]):
            merged[-1] = ("phrase", merged[-1][1] + ws)
        else:
            merged.append((kind, ws))
    for j in range(len(merged) - 1):             # a leading one-word phrase joins the next phrase
        k, ws = merged[j]
        if k == "phrase" and len(ws) == 1 and merged[j + 1][0] == "phrase" and not re.search(r"[.!?,]$", ws[0]["w"]):
            merged[j + 1] = ("phrase", ws + merged[j + 1][1]); merged[j] = (None, [])
    merged = [m for m in merged if m[0]]

    caps = []
    for kind, ws in merged:
        text = " ".join(w["w"] for w in ws)
        caps.append(dict(kind=kind, text=text, a=round(ws[0]["s"], 2), t=[round(w["s"], 2) for w in ws]))
    texs = [c for c in caps if c["kind"] == "tex"]
    for c in texs[:-1]: c["text"] = c["text"].lower()
    if texs: texs[-1]["text"] = texs[-1]["text"].upper()
    _pick_tracks(caps)
    for j, c in enumerate(caps):
        c["b"] = round(caps[j + 1]["a"] - CAP_GAP, 2) if j + 1 < len(caps) else round(s1 + 0.1, 2)
    return caps


def _pick_tracks(caps):
    """Turn roughly one phrase in four into a `track` caption (letters closing in), preferring
    short framing/contrast lines; never the first caption, never two in a row."""
    ph = [j for j, c in enumerate(caps) if c["kind"] == "phrase"]
    want = max(1, round(len(ph) / 4)) if len(ph) >= 3 else 0
    scored = []
    for j in ph:
        if j == 0: continue
        c = caps[j]; n = len(c["text"].split())
        dur = (caps[j + 1]["a"] if j + 1 < len(caps) else c["t"][-1] + 0.5) - c["a"]
        s = 2.0 * len(TRACK_WORDS.findall(c["text"])) + (1 if 2 <= n <= 4 else -1) + (1 if dur >= 0.7 else -2)
        scored.append((s, j))
    chosen = []
    for s, j in sorted(scored, reverse=True):
        if len(chosen) >= want or s < 1: break
        if any(abs(j - k) <= 1 for k in chosen): continue
        chosen.append(j)
    for j in chosen:
        caps[j]["kind"] = "track"


def pick_cut(caps, words, i0, i1, s0, s1):
    """SCUT: start of the payoff line (the last sentence, or the last two if the last is a short
    punch line), kept so the wide shot lasts >= 40% and the close-up >= 2.5 s."""
    sents = [[i for i in s if i0 <= i <= i1] for s in sentences(words)]
    sents = [s for s in sents if s]
    pay = sents[-1]
    if len(pay) <= 3 and len(sents) > 1: pay = sents[-2]
    scut = words[pay[0]]["s"] - 0.08
    dur = s1 - s0
    starts = [c["a"] - 0.08 for c in caps]
    lo, hi = s0 + 0.4 * dur, s1 - 2.5
    if not (lo <= scut <= hi):
        ok = [t for t in starts if lo <= t <= hi]
        scut = min(ok, key=lambda t: abs(t - scut)) if ok else s0 + 0.62 * dur
    return round(scut, 2)


def plan_edit(words, start=None, end=None):
    bite = pick_soundbite(words, start=start, end=end)
    caps = build_captions(words, bite["i0"], bite["i1"], bite["s1"])
    scut = pick_cut(caps, words, bite["i0"], bite["i1"], bite["s0"], bite["s1"])
    return bite, caps, scut
