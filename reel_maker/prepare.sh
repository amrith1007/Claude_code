#!/usr/bin/env bash
# Make a clean 30 fps copy of the raw clip and a 16 kHz mono wav for transcription.
# Usage: ./prepare.sh RAW_VIDEO [CROP]
#   CROP is an ffmpeg crop (w:h:x:y) for the real picture, e.g. 1280:720:144:0 for a
#   phone screen recording with side bars. The renderer expects a 1280x720 result.
set -euo pipefail
cd "$(dirname "$0")"
W="${REEL_WORK:-$PWD/work}"; mkdir -p "$W/raw"
CROP="${2:-iw:ih:0:0}"
ffmpeg -v error -y -i "$1" -vf "crop=$CROP,scale=1280:720,fps=30" -c:v libx264 -crf 14 -preset fast \
  -c:a aac -b:a 192k "$W/raw/clean30.mp4"
ffmpeg -v error -y -i "$W/raw/clean30.mp4" -ac 1 -ar 16000 "$W/raw/audio16k.wav"
echo "prepared: $W/raw/clean30.mp4"
