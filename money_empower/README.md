# Money Empower – "Stop Chasing Money" short

A 13-second vertical short (1080x1920, 30 fps) in a minimalist stick-figure
style: a crowd marches toward a cliff, each figure chasing a coin that hangs
from a stick on its own back. One figure rips the stick off on the drop,
plants the coin, and the stack grows on every beat until it lifts him above
the crowd.

- Captions: `STOP CHASING MONEY.` / `MAKE IT WORK FOR YOU.`
- Brand mark: `MONEY EMPOWER™` on the cliff face, visible the whole time
- Output: `output/money_empower_short.mp4`

## Beat map (song: X-COOL Ultra Slowed, ~91 BPM, 0.6594 s per beat)

The clip uses the song from 5.292 s, so the drop (song 7.93 s) lands on
video beat 4.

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

## Re-render

```bash
pip install pycairo opencv-python-headless pillow numpy
python3 make_short.py --audio "X-COOL Ultra Slowed.mp4" --out output/money_empower_short.mp4
python3 make_short.py --stills 2.7,10.7 --outdir previews   # single frames to check
```

Captions, brand text and timing constants are at the top of `make_short.py`
(`CAPTION_1`, `CAPTION_2`, `BRAND`, `BEAT`, `AUDIO_START`). A full render
takes about 30 s on 4 cores.

The caption font is Chakra Petch (SIL Open Font License, see `fonts/OFL.txt`).
