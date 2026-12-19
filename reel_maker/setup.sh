#!/usr/bin/env bash
# One-time setup: Python venv, fonts and models. Needs ffmpeg, curl, unzip, and libEGL for MediaPipe
# (macOS: brew install ffmpeg; Debian/Ubuntu: sudo apt-get install -y ffmpeg libegl1 libgles2).
# Then start the app with ./run.sh
set -euo pipefail
cd "$(dirname "$0")"
command -v ffmpeg >/dev/null || { echo "ffmpeg is missing (macOS: brew install ffmpeg, Ubuntu: sudo apt-get install ffmpeg)"; exit 1; }
W="${REEL_WORK:-$PWD/work}"
mkdir -p "$W"/{fonts,models,out,cache}
PY="${PYTHON:-python3}"
[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt
# Inter Display (OFL) from the official release
if [ ! -f "$W/fonts/InterDisplay-Black.ttf" ]; then
  tmp="$(mktemp -d)"; curl -sfL -o "$tmp/inter.zip" https://github.com/rsms/inter/releases/download/v4.1/Inter-4.1.zip
  for w in Black ExtraBold Bold Light; do unzip -o -q -j "$tmp/inter.zip" "extras/ttf/InterDisplay-$w.ttf" -d "$W/fonts"; done
  rm -rf "$tmp"
fi
[ -s "$W/models/seg2.tflite" ] || curl -sfL -o "$W/models/seg2.tflite" \
  https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_multiclass_256x256/float32/latest/selfie_multiclass_256x256.tflite
if [ ! -d "$W/models/parakeet" ]; then
  curl -sfL https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8.tar.bz2 \
    | tar xj -C "$W/models" && mv "$W/models"/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8 "$W/models/parakeet"
fi
echo "setup done: $W"
