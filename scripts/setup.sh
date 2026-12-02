#!/usr/bin/env bash
# Project-local setup only (no global installs). Run once in a fresh checkout.
set -euo pipefail
cd "$(dirname "$0")/.."
(cd backend && { [ -d .venv ] || uv venv -q .venv --python 3.13; } && uv pip install -q -p .venv -r requirements.txt -r requirements-dev.txt)
(cd frontend && npm ci --no-fund --no-audit)
echo "Setup done. Start PostgreSQL and set JARVIS_DATABASE_URL (default postgresql://jarvis:jarvis@127.0.0.1:5432/jarvis)."
