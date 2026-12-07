#!/bin/sh
# Rebuild DISCIPLINE from scratch. Clone mode: films/discipline/ inside the lemo-opuscar library; or set LIB.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
LIB=${LIB:-$(cd "$HERE/../.." && pwd)}; export LIB
[ -f "$LIB/core/render/video.mjs" ] || { echo "set LIB to the library folder"; exit 1; }
PY="$LIB/.venv/bin/python"
[ -s "$HERE/fonts/Archivo-VF.ttf" ] || curl -fsSL -g -o "$HERE/fonts/Archivo-VF.ttf" "https://raw.githubusercontent.com/google/fonts/86aced91de05cd4f96a06838124cca45be337b2b/ofl/archivo/Archivo[wdth,wght].ttf"
cd "$LIB"
$PY core/tts/tts.py "$HERE/lines.json" "$HERE/voices"                  # 1. Kokoro narration (bf_emma)
$PY core/tts/asr_check.py "$HERE/lines.json" "$HERE/voices" --lang en || echo "! whisper check skipped/failed (needs huggingface.co)"
$PY "$HERE/tools/words.py"                                            # 2. word timings → subtitles
$PY "$HERE/music/score.py"                                            # 3. score (numpy synthesis)
node core/render/events.mjs "$HERE"                                   # 4. timeline → events.json
$PY "$HERE/mix.py"                                                    # 5. foley + glide + voice + score → out/mix.wav
$PY "$HERE/tools/subs.py"                                             # 6. subtitles_en.srt (asserted hold times)
node core/render/video.mjs "$HERE" --fps 24 --workers 4 --out "$HERE/out/video.mp4"   # 7. picture
$PY "$HERE/master.py"                                                 # 8. −14 LUFS, −1.2 dBTP
ffmpeg -y -loglevel error -i "$HERE/out/video.mp4" -i "$HERE/out/master.wav" -map 0:v -map 1:a -c:v copy -c:a aac -b:a 256k -ar 48000 -shortest -movflags +faststart "$HERE/discipline.mp4"
node core/render/still.mjs "$HERE" 39.6 --out "$HERE/out/poster" --prefix p_ && cp "$HERE/out/poster/p_39.6.jpg" "$HERE/poster.jpg"
