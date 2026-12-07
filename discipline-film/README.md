# Discipline — a 44-second motion-graphics film

Swiss Motion Graphics style (from [lemo-opuscar](https://github.com/lemomo-ai/lemo-opuscar)), made entirely in code: canvas frames rendered headless, Kokoro narration, numpy-synthesized score and foley.

- **Film:** `discipline.mp4` (1920×1080, 24 fps, −14 LUFS) · poster `poster.jpg` · subtitles `subtitles_en.srt` (also burned in)
- **Idea:** motivation is the one orange dot that drifts off-grid and leaves; discipline is a grid of days, one black block per beat, 364 of them (missed days in grey, never two in a row). At the turn the dot returns and snaps on grid as day 365; the camera pushes into it: *discipline.*
- **Plan:** `TREATMENT.md` · **credits:** `CREDITS`

## Rebuild
Place this folder at `films/discipline/` inside a clone of lemo-opuscar (or set `LIB=<path to the clone>`), run `sh plugin/skills/lemo-opuscar/scripts/setup.sh deps voice` there once, then `sh build.sh`.
