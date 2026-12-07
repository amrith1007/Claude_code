"""Word timings without Whisper (huggingface.co unreachable here): split each TTS line into voiced
chunks at pauses, map sentences/phrases to chunks, and spread words inside a chunk by letter count.
Writes voices/words_rel.json = {id: [start of each word, seconds from line start]}."""
import json, os, re, numpy as np, soundfile as sf
D = os.path.dirname(os.path.abspath(__file__)) + '/..'
lines = json.load(open(f'{D}/lines.json'))
out = {}
for L in lines:
    y, sr = sf.read(f"{D}/voices/{L['id']}.wav")
    if y.ndim > 1: y = y.mean(1)
    hop = int(sr * .01); fr = np.sqrt(np.convolve(y ** 2, np.ones(hop) / hop, 'same')[::hop])
    on = fr > fr.max() * .06
    # voiced chunks separated by >= 140 ms of quiet
    chunks, i, n = [], 0, len(on)
    while i < n:
        if on[i]:
            j = i
            while j < n and (on[j] or (j + 14 < n and on[j:j + 14].any())): j += 1
            chunks.append((i * .01, j * .01)); i = j
        else: i += 1
    words = L['text'].split()
    # phrase groups end at punctuation
    groups, cur = [], []
    for w in words:
        cur.append(w)
        if re.search(r'[.?!,]$', w): groups.append(cur); cur = []
    if cur: groups.append(cur)
    if len(chunks) != len(groups):            # fall back to one chunk spanning everything
        chunks = [(chunks[0][0], chunks[-1][1])]; groups = [words]
    res = []
    for (a, b), g in zip(chunks, groups):
        lens = [len(re.sub(r'[^A-Za-z0-9]', '', w)) + 1 for w in g]; tot = sum(lens); acc = 0
        for l in lens: res.append(round(a + (b - a) * acc / tot, 3)); acc += l
    out[L['id']] = res
    print(L['id'], len(chunks), 'chunks', res)
json.dump(out, open(f'{D}/voices/words_rel.json', 'w'))
