#!/usr/bin/env bash
# Runs the three JARVIS processes locally: API (serves the built web app), one worker and the scheduler.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f frontend/dist/index.html ] || scripts/build.sh
cd backend
PY=.venv/bin/python
trap 'kill 0' EXIT
$PY -m jarvis.scheduler &
$PY -m jarvis.worker &
$PY -m uvicorn --factory jarvis.api.app:app_factory --host 127.0.0.1 --port "${PORT:-8000}"
