#!/bin/sh
# HOW MONEY WORKS — full rebuild. Needs: Blender as a Python module (bpy 5.0, Python 3.11: `uv venv -p 3.11 && uv pip install bpy`),
# the lemo-opuscar library (LIB) for Kokoro TTS and audio helpers, ffmpeg.
set -e
HERE=$(cd "$(dirname "$0")" && pwd); LIB=${LIB:-$(cd "$HERE/../.." && pwd)}; export LIB
BPY=${BPY:-/opt/bpyenv/.venv/bin/python}; PY="$LIB/.venv/bin/python"
$PY "$LIB/core/tts/tts.py" "$HERE/lines.json" "$HERE/voices"          # 1. announcer lines (Kokoro, af_nova)
$BPY "$HERE/events.py"                                                # 2. sound events from the scene logic
$PY "$HERE/mix.py" && $PY "$HERE/master.py"                           # 3. PA voice + music box + foley → −14 LUFS
SAMPLES=8 PCT=50 $BPY "$HERE/render.py" 0 1355                        # 4. Blender Cycles, 960×540, ~6 s/frame on 4 CPU cores
$PY "$HERE/compose.py"                                                # 5. upscale to 1080p, draw type pinned to the 3D objects
ffmpeg -y -loglevel error -framerate 24 -i "$HERE/out/comp/c_%05d.jpg" -i "$HERE/out/master.wav" -map 0:v -map 1:a \
  -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -c:a aac -b:a 256k -shortest -movflags +faststart "$HERE/how-money-works.mp4"
