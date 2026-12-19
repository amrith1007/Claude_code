# Money Empower shorts

Two 13-second vertical shorts (1080x1920, 30 fps) in a minimalist
stick-figure style. Both use the song "X-COOL (Ultra Slowed)", cut so the drop
lands on video beat 4. Both carry the brand mark `MONEY EMPOWER™` on the cliff
face for the whole clip.

| Video | Script | Output |
|-------|--------|--------|
| Stop chasing money | `make_short.py` | `output/money_empower_short.mp4` |
| Don't follow the crowd blindly | `make_dont_follow.py` | `output/money_empower_dont_follow.mp4` |

Song: ~91 BPM, 0.6594 s per beat. Both clips start the song at 5.292 s, so its
drop (7.93 s into the song) lands on video beat 4 (2.64 s).

---

## 1. "Stop Chasing Money"

A crowd marches toward a cliff. Each figure is chasing a coin that hangs from a
stick on its own back. On the drop, one figure rips his stick off and plants
the coin. The stack then grows on every beat until it lifts him above the
crowd.

- Captions: `STOP CHASING MONEY.` / `MAKE IT WORK FOR YOU.`

| Video time | Beat | What happens |
|-----------:|-----:|--------------|
| 0.00 s | 0 | Crowd marching; every footstep lands on a beat |
| 1.32 s | 2 | Hero stops; reaches back and grabs the stick |
| **2.64 s** | **4 (drop)** | Rips the stick off: flash, he lights up, coin flips into his hand, caption 1 types on |
| 3.96 s | 6 | Places the coin on the floor |
| 4.62 s | 7 | Hops onto the coin |
| 5.28–9.89 s | 8–15 | Stack grows on every beat: 3, 5, 8, 13, 21, 34, 55, 89 coins |
| 7.91 s | 12 | Caption 2 types on |
| 10.55 s | 16 | Top reached: victory pose, light burst |
| 11.6–13.2 s | 17–20 | Power pose, beat sparkles, fade out |

## 2. "Don't Follow the Crowd Blindly"

A crowd wearing gold blindfolds marches toward a cliff edge, and the people in
front keep walking off it. One walker's foot lands on nothing. He catches
himself and tears his blindfold off on the drop. Then he sees where everyone
is going.

He turns round at the edge and pulls the blindfold off the next person every
other beat. Each person he frees stops, looks down, turns round and walks away
from the edge, against the crowd. Everyone else keeps marching over. In the
end he follows the people he freed.

- Captions: `DON'T FOLLOW THE CROWD BLINDLY.` / `OR YOU'LL FALL WITH THEM.`

| Video time | Beat | What happens |
|-----------:|-----:|--------------|
| 0.00 s | 0 | Blindfolded crowd marching; every footstep lands on a beat; the front walkers fall off the edge |
| 1.98 s | 3 | Hero's foot steps onto nothing: he windmills over the drop while the walker ahead of him falls |
| 2.50 s | 3.8 | He pulls back from the edge; hands go to the blindfold |
| **2.64 s** | **4 (drop)** | Tears the blindfold off: flash, he lights up, the blindfold is flung into the drop, caption 1 types on |
| 2.8–3.7 s | 4.25–5.6 | Looks down into the drop, then turns round at the edge to face the crowd |
| 4.62, 5.93, 7.25, 8.57, 9.89 s | 7, 9, 11, 13, 15 | Pulls a blindfold off the walker reaching him: sparks, it flies into the drop; the freed person turns on the next beat and walks away |
| 7.91 s | 12 | Caption 2 types on |
| 10.55 s | 16 | Raises his arm: a last call to the crowd |
| 11.2–13.2 s | 17–20 | Walks away with the people he freed; the next blindfolded walker goes over the edge; fade out |

## Walking off the edge (both videos)

Walkers who reach the edge fall the way a person would, and no part of them
ever passes through the rock:

- Nobody walks on air. A walker's last step always lands on the rock, at or
  just short of the brink; a step that would land past it is shortened.
- The next step finds nothing. The stepping foot drops below the floor line,
  the standing knee gives way, and the body tips forward over the planted foot.
  The body then leaves the edge with the speed it had built up and drops.
- In the air the arms fly up and the legs run on nothing. The foot that pushed
  off slides over the lip of the rock before it drops. A foot that swings
  against the cliff face stops there and the knee bends instead.
- A collision check covers every limb, the head and, in the first video, the
  stick and coin. If anything would touch the rock, it pushes the falling figure
  clear, and the figure never drifts back in.

The settings are listed under "walking off the edge" in each script: `BRINK`,
`BUCKLE`, `TOPPLE_K`, `BETA_REL`, `KEEP`, `TRAIL_LEG` and `LEAD_LEG`.

---

## Re-render

```bash
pip install pycairo opencv-python-headless pillow numpy
python3 make_short.py       --audio "X-COOL Ultra Slowed.mp4" --out output/money_empower_short.mp4
python3 make_dont_follow.py --audio "X-COOL Ultra Slowed.mp4" --out output/money_empower_dont_follow.mp4
python3 make_dont_follow.py --stills 2.7,4.8 --outdir previews   # single frames to check
```

Settings are at the top of each script:

- Captions and brand text: `CAPTION_1`/`CAPTION_2` or `CAPTIONS`, and `BRAND`.
- Timing: `BEAT` and `AUDIO_START`.
- In `make_dont_follow.py`, the beats on which a blindfold comes off: `SAVE_BEATS`.

A full render takes about 35 s on 4 cores.

The audio is decoded to WAV before it is cut. The AAC track in the source file
has a 40 ms gap in its timestamps, so cutting the compressed stream directly
would shift the music against the picture.

The caption font is Chakra Petch (SIL Open Font License, see `fonts/OFL.txt`).
