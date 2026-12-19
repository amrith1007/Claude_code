#!/usr/bin/env bash
# Start the reel maker web app: ./run.sh [--port 7860] [--host 127.0.0.1]
set -euo pipefail
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || { echo "run ./setup.sh first"; exit 1; }
export GLOG_minloglevel=2 TF_CPP_MIN_LOG_LEVEL=2
exec .venv/bin/python app.py "$@"
