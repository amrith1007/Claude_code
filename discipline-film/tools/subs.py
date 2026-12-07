"""Subtitles: the same intervals the page draws (window.SUBS via events export is not available, so recompute) → subtitles_en.srt"""
import json, os, sys
D = os.path.dirname(os.path.abspath(__file__)) + '/..'
lines = json.load(open(f'{D}/lines.json')); dur = json.load(open(f'{D}/voices/dur.json'))
L = [l for l in lines if l['id'] != 'L7']; cues = []
for i, l in enumerate(L):
    need = max(1.8, dur[l['id']] + .6); nxt = L[i + 1]['t'] - .05 if i + 1 < len(L) else 1e9
    t1 = min(max(l['t'] + need, min(l['t'] + dur[l['id']] + 1.2, nxt)), nxt)
    assert t1 - l['t'] >= need - 1e-6, l['id']
    cues.append({'t0': l['t'], 't1': round(t1, 3), 'text': l['text']})
cues.append({'t0': 38.0, 't1': 44.0, 'text': 'discipline.'})
fmt = lambda s: '%02d:%02d:%02d,%03d' % (int(s // 3600), int(s % 3600 // 60), int(s % 60), round((s % 1) * 1000))
with open(f'{D}/subtitles_en.srt', 'w') as f:
    for i, c in enumerate(cues, 1): f.write(f"{i}\n{fmt(c['t0'])} --> {fmt(c['t1'])}\n{c['text']}\n\n")
print(open(f'{D}/subtitles_en.srt').read())
