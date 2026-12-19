# reel_maker

Scripts that turn a horizontal speech clip into a ~19 s vertical (1080×1920) reel
with animated captions, a cinematic grade, a logo end card, and a song whose drop
lands on the logo. No video editor is involved: every frame is built in Python
and encoded with ffmpeg.

## What the reel looks like

| Time | Shot | Notes |
|---|---|---|
| 0 – 9.8 s | Wide shot in a 1080×726 band between black bars | captions over the chest |
| 9.8 – 15.3 s | Close-up that follows the speaker's head | cut lands on the payoff line |
| 15.3 – 19.1 s | Logo end card | the song's drop hits on the cut, with a small zoom bump |

Caption styles (set per phrase in `CAPS` in `render_video.py`):

- `phrase`: words appear one by one at their spoken timestamps
- `track`: the phrase appears with its letters closing in from wide spacing
- `big`: a giant word behind the speaker (the fill is hidden where the person is, and an outline is drawn over them)
- `tex`: a giant word drawn as a negative (it inverts the picture inside the letters)

All caption styles sit on one line (`CAP_Y`), aligned on cap height, for readability.

B-roll: optional stock clips (the `BROLL` list) replace the speaker over chosen lines,
for example a crowd on "what most people aren't" or an alarm clock on "Consistent,". They use the same
framing and grade, and the person mask works on them too (big words go behind a boxer).
`broll_search.py` searches and downloads Pixabay clips; it needs a key in `PIXABAY_API_KEY`.

Look (footage only; text and logo stay clean): per-shot black and white points so all
clips match, luminance-only sharpening, then a cinematic grade (calmer reds, S-curve contrast,
teal shadows and warm highlights, matte blacks, vignette, fine grain). Encoded at CRF 14 with `-tune film`.

An optional glitch burst at cuts (`GLITCH_ON`) is off by default.

## Tools

- **ffmpeg**: decode, crop, encode, mux
- **Python + NumPy + Pillow**: frame compositing, text, effects, grade, audio mixing
- **sherpa-onnx + NVIDIA Parakeet TDT 0.6B**: transcription with word timestamps
- **MediaPipe selfie multiclass segmentation**: person mask (behind-the-speaker text, head tracking)
- **Inter Display** (rsms/inter, OFL): caption font
- **Pixabay API**: B-roll search and download (optional)

## Usage

```bash
./setup.sh                                  # venv, fonts, models -> work/
./prepare.sh raw.mp4 1280:720:144:0         # crop to the real picture, 30 fps -> work/raw/
.venv/bin/python transcribe.py              # -> work/raw/words.json (prints words with times)
cp my_song.wav work/song.wav                # background song (wav, 44.1 kHz)
cp my_logo.png work/logo.png                # 1080x1920 end card
PIXABAY_API_KEY=... .venv/bin/python broll_search.py search "boxing training"   # optional B-roll
PIXABAY_API_KEY=... .venv/bin/python broll_search.py get 52101
.venv/bin/python find_drop.py work/song.wav # overview: find the drop
.venv/bin/python find_drop.py work/song.wav 79   # zoom in: first hit where bass jumps
```

Then edit the settings for the clip at the top of `render_video.py` and `mix_audio.py`:

- `S0`, `S1`: in and out points of the soundbite in the source (seconds)
- `SCUT`: when to cut from the wide shot to the close-up
- `CAPS`: caption text, style and timing, taken from `words.json`
- `BROLL`: (start, end, clip, clip in-point) for each B-roll shot
- `MUSIC_DB`, `DROP_DB`: music level under the speech and on the logo

```bash
.venv/bin/python render_video.py            # -> work/out/video_only.mp4
.venv/bin/python mix_audio.py 79.08         # drop time in the song -> work/out/mix.wav
ffmpeg -i work/out/video_only.mp4 -i work/out/mix.wav -c:v copy -c:a aac -b:a 192k \
       -shortest -movflags +faststart reel.mp4
```

Set `REEL_WORK=/some/folder` to keep media somewhere other than `./work`.
Media, models and outputs are git-ignored; only the scripts are tracked.

## Requirements

- Python 3.10+, ffmpeg
- `libegl1` / `libgles2` for MediaPipe on headless Linux
- About 500 MB of disk for the speech model

The renderer expects a 1280×720 source; `prepare.sh` scales to that size.
