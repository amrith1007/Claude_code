# Choose your pain — 12 s vertical short (1080×1920, 30 fps)

Two golden balls, two tracks. The top ball pushes through "5 years of pain" (spikes) and settles, glowing, in "50 years of comfort". The bottom ball swings in "5 years of comfort", then drifts onto "50 years of pain" and turns grey on the spikes. End line: **Choose your pain. Discipline now. Freedom later.**

Made in code: canvas frames (`film.js`) rendered headless with the lemo-opuscar tools, synthesized sound (`mix.py`), loudness −14 LUFS (`master.py`). Font: Archivo (SIL OFL 1.1).

Rebuild (from a lemo-opuscar clone, with this folder at `films/choose-your-pain/`):
`node core/render/events.mjs films/choose-your-pain --size 1080x1920 && .venv/bin/python films/choose-your-pain/mix.py && node core/render/video.mjs films/choose-your-pain --fps 30 --size 1080x1920 --out films/choose-your-pain/out/video.mp4 && .venv/bin/python films/choose-your-pain/master.py`, then mux `out/video.mp4` + `out/master.wav` with ffmpeg.

## Version with the reference background music
`choose-your-pain-bgm.mp4`: same picture, with the background music from the reference clip the user supplied. That music is looped with a crossfade to 12 s and faded out (`bgmix.py`), with the film's sound effects underneath at a lower level. The music isn't part of this repo. Check you have the rights to it before posting.
