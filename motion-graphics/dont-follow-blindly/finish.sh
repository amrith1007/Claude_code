#!/usr/bin/env bash
# 1) Render the HyperFrames composition, 2) finish it with ffmpeg (grade, grain, loudness).
set -euo pipefail
cd "$(dirname "$0")"
npx --yes hyperframes@0.10.42 render -q delivery -o render.mp4
ffmpeg -y -i render.mp4 -t 11.07 \
  -vf "eq=contrast=1.06:saturation=1.05,noise=c0s=4:c0f=t+u,format=yuv420p" \
  -c:v libx264 -preset slow -crf 21 -tune grain -profile:v high -movflags +faststart \
  -af "loudnorm=I=-14:TP=-1.5:LRA=11,alimiter=limit=0.84" -ar 48000 -c:a aac -b:a 192k \
  dont-follow-blindly_motion.mp4
rm -f render.mp4
