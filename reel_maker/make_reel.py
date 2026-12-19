#!/usr/bin/env python3
"""Make a finished vertical reel from a raw speech video and a song.

  .venv/bin/python make_reel.py --video talk.mp4 --song track.mp3 [--logo logo.png] [--broll]
                                [--start 12.0 --end 27.5] [--out reel.mp4]
  .venv/bin/python make_reel.py --plan work/out/talk_reel.plan.json [--out reel_v2.mp4]

--start/--end pick the soundbite yourself (seconds in the raw video; snapped to whole words).
--broll needs PIXABAY_API_KEY in the environment; without it B-roll is skipped.
--plan re-renders from a saved plan (edit captions, cut, B-roll or the drop time in it first).
--dry-run prints the plan (soundbite, captions, cut, drop) without rendering.
"""
import argparse, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from reel import pipeline  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--video"); ap.add_argument("--song"); ap.add_argument("--logo")
    ap.add_argument("--broll", action="store_true", help="add Pixabay B-roll (needs PIXABAY_API_KEY)")
    ap.add_argument("--start", type=float, help="soundbite start override (s)")
    ap.add_argument("--end", type=float, help="soundbite end override (s)")
    ap.add_argument("--out", help="output .mp4 (default work/out/<video>_reel.mp4)")
    ap.add_argument("--plan", help="re-render a saved plan.json")
    ap.add_argument("--dry-run", action="store_true", help="only print the plan")
    a = ap.parse_args()

    last = {"pct": -10, "stage": None}

    def progress(f, stage):
        pct = int(f * 100)
        if stage != last["stage"] or pct >= last["pct"] + 10 or pct == 100:
            print(f"[{pct:3d}%] {stage}", flush=True)
            last.update(pct=pct, stage=stage)

    if a.plan:
        plan = json.load(open(a.plan))
        out = a.out or a.plan.replace(".plan.json", "") + "_rerender.mp4"
        rep = pipeline.render_plan(plan, out, progress=progress)
    else:
        if not (a.video and a.song):
            ap.error("--video and --song are required (or use --plan)")
        if a.dry_run:
            pipeline.check_setup()
            plan = pipeline.build_plan(a.video, a.song, a.logo, a.broll, a.start, a.end, progress=progress)
            print(json.dumps({k: plan[k] for k in ["s0", "s1", "scut", "caps", "broll", "drop", "drop_candidates", "soundbite"]}, indent=1))
            return
        rep = pipeline.make_reel(a.video, a.song, a.logo, a.broll, a.start, a.end, a.out, progress=progress)
    print(f"\nreel: {rep['output']}  ({rep['total']:.2f}s, rendered in {rep['seconds']:.0f}s)")


if __name__ == "__main__":
    main()
