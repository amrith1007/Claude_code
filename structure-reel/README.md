# Structure Reel

An 18.6 s vertical (1080×1920, 30 fps) kinetic-typography reel built from scratch
in HTML/SVG. It is modelled on the pacing and format of a reference reel
("Comment STRUCTURE to receive my free structure guide…"). Every prop (glasses,
column, notepad, pens, brick wall, magnifier, key, booklet) is drawn in code.
The soundtrack is synthesised, with no samples and no voice-over.

```
index.html            the composition: open it in a browser to preview (play / scrub)
render.js             frame-exact render → out/structure-reel.mp4
audio/make_audio.py   synthesises audio/soundtrack.wav (pad, pulse, whooshes, hits, foley)
fonts/                Anton, Inter, Playfair Display (SIL OFL, licences included)
```

Rebuild:

```bash
python3 audio/make_audio.py              # needs numpy + scipy
node render.js                           # needs playwright + ffmpeg (≈3 min)
node render.js --stills 2.5,5.9,9.1      # quick PNG checks
node render.js --scale 0.5               # half-res draft
```

Preview: serve the folder (`python3 -m http.server`), then open `index.html`.

## Frame-by-frame breakdown of the reference

The reference is 18.57 s at 720×1280, 30 fps (557 frames). A scene-cut detector
finds no hard cuts. Each change of scene is a speed-ramped camera move: the
camera eases in, accelerates into heavy motion blur, cuts while everything is
blurred, then decelerates on the next set. The audio is a voice-over with an
impact on each transition (≈0.3, 1.2, 2.2, 9.2, 12.8, 14.8 s).

| # | Time (s) | On screen | Motion / transition | Recreated as |
|---|----------|-----------|---------------------|--------------|
| 1 | 0.00–3.30 | "Your **content** is" + round glasses, then **INVISIBLE** (condensed, grey fade, red laser streak). Big "#" glyphs, glass shards, tiny definition text, technical lines and crosshairs | Glasses tumble in with blur (0–0.9). Words blur in letter by letter. INVISIBLE rises from below with blur and an RGB split (2.2). Slow drift, then a whip down (3.0–3.4) | Same beats. Own definition copy |
| 2 | 3.30–4.10 | INVISIBLE now at the top. "not an Editing / problem" + "Video Editing –" definition | The whip lands, then a short hold and a blur-out | Same, with a red marker scribble |
| 3 | 4.10–4.97 | Corinthian column on a faint blueprint. Raised paper corner brackets. Black label "It's a" | The label scales in and the text flickers on/off like a sign | SVG column, flicker at 4.34/4.5/4.64 |
| 4 | 4.97–6.45 | Hard push into the capital, which cracks and sheds debris. "Structure / **Problem**" assemble letter by letter in random order. Definition paragraph | Zoom whip (≈5.0), then a slow drift and a whip-out | Split capital, debris, red underline on "Problem" |
| 5 | 6.45–8.70 | Spiral notepad, red pin, two pens. "*if your script is*" (serif italic), "**Weak**" circled in red, "MOTION DESIGN" fills grey, then black | Whip in from above. Letter-by-letter reveals. The circle is hand-drawn | Same |
| 6 | 8.70–9.23 | Paper tears below "Weak". **USELESS** (dark red) slams up from below | Push + tilt, the bottom half falls away, the word whips in with blur | Two clipped paper halves, falling half |
| 7 | 9.23–12.80 | **OVEREDITING** (red) over a grey brick wall. A magnifier slides in and the lens shows "hides the **Problem**" | Hard cut + impact. Bricks build, the lens slides in from the right. Slow drift, then a zoom-blur out | The lens "sees through" the wall |
| 8 | 12.80–14.85 | **STRUCTURE** (red) + "*Solves it*", a rotating antique key, red "+", definition, corner brackets | Title whips in from the left. The key spins on its Y axis (edge-on ≈13.2, faces front ≈13.9) | CSS 3D rotateY on an SVG key |
| 9 | 14.85–18.57 | CTA: concentric rings, dashed rotating ring, "Want my" booklet "**SCRIPT** *framework*", then a pill that types "“structure”" | The booklet zooms from far with blur. The pill pops at ≈16.6 and the text types out | Same, plus blinking caret and "COMMENT ↓" |

**Look:** light warm-grey paper (#ecebea), near-black ink, one accent red
(#8a1015 for type, #e3162b for streaks and scribbles). The type is a
three-voice system: a condensed display face (Anton), a geometric sans (Inter)
and an italic serif (Playfair). Soft grain and vignette. Realistic props with
long drop shadows. Small "technical" texture (definitions, dot glyphs,
crosshairs) fills empty space.

**Edit grammar:** a new idea arrives every ~2–3 s. Each scene has one hero word,
one prop and one red accent. Motion blur is always tied to velocity: the
renderer derives it from each element's movement between sub-frames with a
180° shutter.

## Voice-over slot

The visuals follow this script (record it over the soundtrack if you want a VO):

> Your content is invisible. Not because of editing — it's a structure problem.
> If your script is weak, motion design is useless. Overediting just hides the
> problem. Structure solves it. Want my script framework? Comment "structure".

## Customising

All copy is in `index.html` (search for the text). Scene timings are the
`scene(name, start, end)` calls and the keyframes inside each block. Sound cues
in `audio/make_audio.py` use the same timestamps. After changing timings,
regenerate the audio, then render.
