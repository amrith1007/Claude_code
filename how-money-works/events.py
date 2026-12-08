"""Sound events from the same scene logic (run with the bpy python): coin landings, bounces, hops → events.json"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import scene as S
ev = [{'t': t, 'type': 'chime'} for t in (5.0, 13.5, 23.5, 37.0, 45.0)]
land = lambda ts, n, dt: [ts + k * dt + 0.30 for k in range(n)]
for t in land(19.6, 2, .12) + land(20.2, 5, .12): ev.append({'t': t, 'type': 'clink', 'g': .8})
for i, (n, ts) in enumerate(zip(S.STACKS_B, S.B_TIMES)):
    for k, t in enumerate(land(ts, n, .085 if i == 0 else .07)): ev.append({'t': t, 'type': 'clink', 'g': .7, 'silver': k == 0})
for i in range(3):
    for t in land(38.6 + i * .25, 3, .1): ev.append({'t': t, 'type': 'clink', 'g': .6})
    for k in range(4): ev.append({'t': 40.9 + k * .6 + i * .12 + .33, 'type': 'clink', 'g': .9})
ev += [{'t': 17.2, 'type': 'coinland'}, {'t': 9.6, 'type': 'hop'}, {'t': 10.4, 'type': 'thud'}, {'t': 11.0, 'type': 'hop'}, {'t': 11.7, 'type': 'thud'},
       {'t': S.T_BIG_LAND, 'type': 'bigcoin'}, {'t': S.T_BIG - 0.1, 'type': 'whoosh'}]
json.dump({'dur': S.DUR, 'ev': sorted(ev, key=lambda e: e['t'])}, open(f'{HERE}/events.json', 'w'))
print(len(ev), 'events')
