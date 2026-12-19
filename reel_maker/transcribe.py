"""Transcribe a video or audio file and print words with timestamps (debug helper).
Usage: .venv/bin/python transcribe.py INPUT [words.json]"""
import json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from reel import config, transcribe  # noqa: E402

src = sys.argv[1]
with tempfile.TemporaryDirectory() as d:
    wav = os.path.join(d, "a16k.wav")
    subprocess.run([config.FFMPEG, "-v", "error", "-y", "-i", src, "-ac", "1", "-ar", "16000", wav], check=True)
    words = transcribe.transcribe(wav)
if len(sys.argv) > 2:
    json.dump(words, open(sys.argv[2], "w"))
print(" ".join(f"{w['w']}@{w['s']:.2f}" for w in words))
