"""raw speech video + song (+ logo) -> finished 1080x1920 reel. Used by make_reel.py and app.py.

Stages (each reported through `progress(fraction, stage)`):
  prepare     find the real picture, crop, 30 fps, work size        (cached per video)
  transcribe  words with timestamps                                  (cached per video)
  edit        soundbite, captions, close-up cut
  music       find the song's drop
  broll       optional Pixabay clips over middle lines
  render      frames -> video_only.mp4
  mix + mux   audio bed with the drop on the card cut -> reel.mp4

The full set of decisions is saved as plan.json next to the output. Edit it and run
`make_reel.py --plan plan.json` to re-render with your changes.
"""
import hashlib, json, os, shutil, subprocess, time
from . import config, media, transcribe, edit, music, broll as broll_mod, render


def _hash_file(path, limit=64 << 20):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        h.update(f.read(limit))
    h.update(str(os.path.getsize(path)).encode())
    return h.hexdigest()[:16]


def check_setup():
    missing = [p for p in [config.SEG_MODEL, os.path.join(config.ASR_DIR, "tokens.txt"), config.font_path("Black")]
               if not os.path.exists(p)]
    if missing:
        raise RuntimeError("models/fonts missing (run ./setup.sh): " + ", ".join(missing))
    if not shutil.which(config.FFMPEG):
        raise RuntimeError("ffmpeg not found on PATH")


def prepare(video, log=print, progress=None):
    """Cached: active-area crop, normalised clip, 16 kHz wav, words."""
    P = progress or (lambda f, s: None)
    d = os.path.join(config.WORK, "cache", _hash_file(video))
    os.makedirs(d, exist_ok=True)
    meta_p = os.path.join(d, "prepare.json")
    if os.path.exists(meta_p) and os.path.exists(os.path.join(d, "words.json")):
        meta = json.load(open(meta_p))
        log(f"using cached prep: picture {meta['crop']} -> {meta['size']}")
        return d, meta, json.load(open(os.path.join(d, "words.json")))
    info = media.probe(video)
    if not info.get("has_video"): raise RuntimeError("the video file has no video stream")
    if not info.get("has_audio"): raise RuntimeError("the video file has no audio (speech) track")
    P(0.01, "finding the picture area")
    crop = media.detect_active_area(video, info, log=log)
    log(f"input {info['width']}x{info['height']} @ {info['fps']:.2f} fps, {info['duration']:.1f}s; picture area {crop[2]}x{crop[3]}+{crop[0]}+{crop[1]}")
    P(0.04, "normalising video")
    size = media.normalize(video, crop, os.path.join(d, "clean30.mp4"), os.path.join(d, "audio16k.wav"))
    P(0.08, "transcribing speech")
    words = transcribe.transcribe(os.path.join(d, "audio16k.wav"), log=log)
    json.dump(words, open(os.path.join(d, "words.json"), "w"))
    meta = dict(source=os.path.abspath(video), crop=list(crop), size=list(size), input=info)
    json.dump(meta, open(meta_p, "w"), indent=1)
    return d, meta, words


def build_plan(video, song, logo=None, use_broll=False, start=None, end=None, out_dir=None, log=print, progress=None):
    P = progress or (lambda f, s: None)
    d, meta, words = prepare(video, log, P)
    P(0.15, "choosing the soundbite")
    bite, caps, scut = edit.plan_edit(words, start, end)
    log(f"soundbite {bite['s0']:.2f}-{bite['s1']:.2f}s ({bite['dur']:.1f}s): \"{bite['text']}\"")
    log(f"close-up from {scut:.2f}s; {len(caps)} captions: " + " | ".join(f"{c['kind']}:{c['text']}" for c in caps))

    P(0.17, "finding the song's drop")
    out_dir = out_dir or os.path.join(config.WORK, "out")
    os.makedirs(out_dir, exist_ok=True)
    song_wav = os.path.join(d, f"song_{_hash_file(song)}.wav")
    s = music.load_song(song, song_wav)
    cut = int(round((bite["s1"] - bite["s0"]) * config.FPS)) / config.FPS
    drops = music.find_drops(s, min_before=cut)
    drop = drops[0][1]
    log(f"song {len(s) / music.SR:.1f}s; drop (first hit) at {drop:.3f}s" +
        (f"; other candidates {[x[1] for x in drops[1:4]]}" if len(drops) > 1 else ""))

    clips = []
    if use_broll:
        P(0.19, "finding B-roll")
        clips = broll_mod.plan_broll(caps, words, bite["i0"], scut, bite["s0"], bite["s1"], log=log)
    return dict(
        video=os.path.abspath(video), src=os.path.join(d, "clean30.mp4"), size=meta["size"], crop=meta["crop"],
        s0=bite["s0"], s1=bite["s1"], scut=scut, card=config.CARD, caps=caps, broll=[list(c) for c in clips],
        soundbite=dict(text=bite["text"], score=bite.get("score"), notes=bite.get("notes")),
        song=song_wav, drop=drop, drop_candidates=[x[1] for x in drops[:5]],
        logo=os.path.abspath(logo) if logo else None, glitch=False,
        sentences=[dict(text=" ".join(words[i]["w"] for i in sn), s=words[sn[0]]["s"], e=words[sn[-1]]["e"])
                   for sn in edit.sentences(words)],
    )


def render_plan(plan, out_path, log=print, progress=None):
    P = progress or (lambda f, s: None)
    t0 = time.time()
    out_dir = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.splitext(out_path)[0]
    vid = stem + ".video_only.mp4"
    mix = stem + ".mix.wav"
    json.dump(plan, open(stem + ".plan.json", "w"), indent=1)
    rep = render.render(plan, vid, progress=lambda f, s=None: P(0.22 + 0.70 * f, s or "rendering"), log=log)
    P(0.93, "mixing audio")
    import soundfile as sf
    song, _ = sf.read(plan["song"], always_2d=True)
    levels = music.mix(plan["src"], plan["s0"], plan["s1"], song, plan["drop"], mix, card=plan.get("card", config.CARD), tmp_dir=out_dir)
    log(f"mix: speech {levels['speech_lufs']} LUFS, music {levels['music_below_speech_db']} dB under it, "
        f"drop +{levels['drop_lift_db']} dB; song starts at {levels['song_in']:.2f}s")
    P(0.97, "muxing")
    subprocess.run([config.FFMPEG, "-v", "error", "-y", "-i", vid, "-i", mix, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-shortest", "-movflags", "+faststart", out_path], check=True)
    for f in (vid, mix, os.path.join(out_dir, "speech.wav")):
        if os.path.exists(f) and not os.environ.get("REEL_KEEP_INTERMEDIATE"): os.remove(f)
    report = dict(output=out_path, seconds=round(time.time() - t0, 1), render=rep, levels=levels,
                  cut_time=levels["cut"], total=levels["total"])
    json.dump(report, open(stem + ".report.json", "w"), indent=1, default=float)
    P(1.0, "done")
    return report


def make_reel(video, song, logo=None, use_broll=False, start=None, end=None, out_path=None, log=print, progress=None):
    check_setup()
    if out_path is None:
        base = os.path.splitext(os.path.basename(video))[0]
        out_path = os.path.join(config.WORK, "out", f"{base}_reel.mp4")
    plan = build_plan(video, song, logo, use_broll, start, end, os.path.dirname(out_path), log, progress)
    rep = render_plan(plan, out_path, log, progress)
    rep["plan"] = plan
    return rep
