# How money works

A 56-second 3D film, 1920×1080 at 24 fps, rendered in Blender. A game-show announcer explains money in four rounds and a final round:

1. **Trade**: barter fails. Bread wants shoes, shoes want fish.
2. **The coin**: one unit everyone accepts, and every good gets a price.
3. **The bank**: 100 is deposited, 10 is kept, 90 is lent, and it repeats. The money in the game grows to 450.
4. **Inflation**: the same 3 crates go from 3 coins to 7.
5. **Trust**: money is trust.

`how-money-works.mp4` is the film. `poster.jpg` is the end frame.

## How it was made

- **3D**: Blender 5.0.1 (Cycles) via `bpy`. `scene.py` builds and animates the scene in Python. `render.py` renders the frames and records where each object lands on screen.
- **Voice**: Kokoro TTS voice `af_nova`, treated as a PA announcer in `mix.py`: band-limited, driven, slapback, hall reverb, and a chime before each round.
- **Music and sound**: synthesized in `mix.py` (music box waltz, drone, clock tick, coin clinks). `master.py` masters to −14 LUFS with a −1.2 dBTP ceiling.
- **Type**: `compose.py` upscales the frames and draws round cards, subtitles and labels pinned to the 3D objects.

`build.sh` rebuilds everything. It runs inside the lemo-opuscar repo, which provides the TTS and render tools.
