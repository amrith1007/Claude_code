"""Show where a song's drops are (debug helper; make_reel.py picks one automatically).
Usage: .venv/bin/python find_drop.py SONG [SOUNDBITE_SECONDS]
Prints candidate first hits, best first. SOUNDBITE_SECONDS (default 15) is how much song is
needed before the drop; drops earlier than that are ranked lower."""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from reel import music  # noqa: E402

with tempfile.TemporaryDirectory() as d:
    song = music.load_song(sys.argv[1], os.path.join(d, "s.wav"))
need = float(sys.argv[2]) if len(sys.argv) > 2 else 15.0
print(f"song {len(song) / music.SR:.1f}s")
for score, t, info in music.find_drops(song, min_before=need):
    print(f"  drop first hit at {t:8.3f}s   score {score:7.1f}   (raw {info['raw_score']})")
