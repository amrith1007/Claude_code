# reel_maker

Upload a raw speech video and a song (plus, optionally, a logo) and get back a finished
~15–22 s vertical reel (1080×1920): animated captions, a cinematic grade, a head-tracked close-up,
optional stock B-roll, and a logo end card that lands on the song's drop. There is no manual editing:
every decision that used to be typed in by hand is now made automatically and saved in a `plan.json`
you can tweak.

## Quick start (your computer)

Needs Python 3.10+, `ffmpeg`, `curl`, `unzip` and, on Linux, `libegl1 libgles2` for MediaPipe
(macOS: `brew install ffmpeg`; Debian/Ubuntu: `sudo apt-get install -y ffmpeg libegl1 libgles2`).

```bash
cd reel_maker
./setup.sh                         # once: venv, Inter Display, MediaPipe and Parakeet models (~700 MB)
./run.sh                           # starts the web app -> open http://127.0.0.1:7860
```

In the page: choose the video, the song, optionally a logo, tick B-roll if you want it, press
**Generate reel**. You get a progress bar, then a preview and a **Download MP4** button. Underneath is
the transcript: click *start* / *end* on any sentences and **Regenerate** to use a different soundbite
(the video is not re-uploaded or re-transcribed).

Command line, same pipeline:

```bash
.venv/bin/python make_reel.py --video talk.mp4 --song track.mp3 --logo logo.png --broll
.venv/bin/python make_reel.py --video talk.mp4 --song track.mp3 --start 41.2 --end 56.0   # choose the soundbite
.venv/bin/python make_reel.py --video talk.mp4 --song track.mp3 --dry-run                 # just show the plan
.venv/bin/python make_reel.py --plan work/out/talk_reel.plan.json --out talk_v2.mp4      # re-render an edited plan
```

Output goes to `work/out/` (`<name>_reel.mp4`, plus `.plan.json` with every decision and
`.report.json` with timing and measured loudness).

### B-roll key

B-roll uses the Pixabay API. Put your key in the environment before starting; it is read only from
`PIXABAY_API_KEY`, sent only to pixabay.com, and never written to files or logs:

```bash
export PIXABAY_API_KEY=...         # or put that line in a file outside the repo and `source` it
./run.sh
```

Without a key the B-roll switch is greyed out and `--broll` simply skips B-roll.

## What it decides for you

| Step | How |
|---|---|
| Picture area | Samples 16 frames: drops black bars (dark in every frame) and strips behind a straight, full-length edge whose content never moves (recorder / app UI), as long as the speaker stays inside; then snaps each cut to the exact edge at full resolution. Works for 16:9, 4:3, portrait, phone screen recordings. |
| Working size | The picture is scaled so the wide-shot window is always 1071×720 "work pixels", the geometry the look was tuned on, so sharpening and close-up framing behave the same for any input size. |
| Transcript | NVIDIA Parakeet TDT 0.6B (int8, sherpa-onnx), in ~35 s chunks split at silences; word ends from the audio energy. |
| Soundbite | Whole sentences, 12–18 s. Scored for: ~15 s long, starts on a sentence that does not lean on earlier context ("And…", "So…", "That…"), no filler or channel chatter ("welcome back", "comments below"), short punchy sentences, contrast words ("not", "never", "just", "most people"), lists, and a short final punch line. Override with start/end. |
| Captions | Split at punctuation and pauses, then into 2–5-word phrases at natural breaks (before "at / and / you…", never after "to / the / don't…"), each guaranteed to fit on one line. One-word sentences and list items ("Consistent, determined,") become `big`; one emphatic sentence-final word ("…special.") becomes `big`; about one phrase in four becomes `track` (preferring framing lines like "the truth is"); a final punch line of ≤3 words becomes `tex` (negative), last word in capitals. |
| Close-up cut | At the start of the payoff line (the last sentence, or the one before a short punch line), kept between 40% of the bite and 2.5 s before the end. |
| Framing | MediaPipe person mask: head top and head x per frame; the close-up (700 px window) follows the smoothed head x, as before. Wide shot fills the band and stays centred unless that would cut the speaker off. |
| B-roll | Lines in the middle of the bite (after the opening sentence, before the close-up cut), turned into visual searches ("people" → "city crowd walking", "consistent" → "alarm clock morning", else the line's content words). Picks the smallest landscape rendition ≥1920×1080 that is long enough, at most 3 clips / 45% of the bite. Clips are resampled to 30 fps by timestamp, so 25 / 23.976 / 60 fps sources play at true speed. |
| Drop | Bass (30–150 Hz) and full-band energy every 50 ms; a drop is a quiet or near-silent gap followed by a bass jump that stays up. Ranked by jump size, gap depth and loudness after; drops too early in the song (not enough song before them for the soundbite) are ranked lower. The first hit is refined to 2.5 ms. |
| Music level | Loudness-measured (BS.1770): speech is loudness-normalised as before; music under the speech is set 10 dB below the speech, the drop section 1.5 dB above that, each measured separately so build-up and drop sit at an even level for any song. The drop's first hit lands on the first frame of the end card. |
| End card | Your logo (any image; 9:16 is used as is, other shapes are fitted on their own background colour), else plain white. The drop zoom centres on the logo's content. |

## Look (unchanged from the approved v11)

Layout: 1080×1920 canvas, footage in a 1080×726 band at y=597. Wide shot → head-tracked close-up → end card with a small zoom bump. Captions in Inter Display (ExtraBold phrases, Black big words), all centred on one line (`CAP_Y`); styles `phrase` (words appear one by one), `track` (letters close in), `big` (giant word behind the speaker, outline over them), `tex` (negative). Footage only: per-shot black/white points, luminance-only sharpening, cinematic grade (calmer reds, S-curve, teal shadows / warm highlights, matte blacks, vignette, fine grain). Encoded with x264 CRF 14, `-preset slow -tune film`. Optional glitch bursts (`"glitch": true` in a plan), off by default.

## Code

```
make_reel.py        CLI
app.py              local web app (Flask)
run.sh              start the web app
setup.sh            venv, fonts, models
reel/
  config.py         paths and layout constants
  media.py          probe, active-picture detection, normalise to work pixels
  segment.py        MediaPipe person mask
  transcribe.py     Parakeet ASR -> words with start/end
  edit.py           soundbite, captions, close-up cut
  broll.py          Pixabay search / pick / download
  music.py          drop detection, loudness-based mix
  render.py         the compositor (grade, sharpening, captions, end card)
  pipeline.py       stages, caching, plan.json
transcribe.py, find_drop.py, broll_search.py   small debug CLIs
tests/
  make_test_media.py        synthetic clips (screen recording, phone, 1080p, portrait, 4:3) + a song with a known drop
  test_edit.py              soundbite / caption / cut rules on made-up transcripts
  test_broll_pick.py        B-roll line choice and rendition choice, Pixabay mocked
  test_app_playwright.js    headless browser run of the web app (upload -> progress -> preview -> download -> regenerate)
```

Set `REEL_WORK=/some/folder` to keep models, cache and outputs somewhere other than `./work`.
Prepared clips and transcripts are cached per video in `work/cache/` (delete it to free space).
Media, models and outputs are git-ignored.

Speed: about 3 minutes for an 18 s reel on 4 CPU cores (most of it compositing at ~3 frames/s).
