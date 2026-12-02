#!/usr/bin/env bash
# Backend tests (needs PostgreSQL, DB jarvis_test), frontend unit tests + typecheck, then browser E2E.
set -euo pipefail
cd "$(dirname "$0")/.."
echo "== backend =="; (cd backend && .venv/bin/pytest -q)
echo "== frontend =="; (cd frontend && npx tsc -b && npx vitest run)
echo "== build ==";    scripts/build.sh >/dev/null
echo "== e2e ==";      NODE_PATH="$(npm root -g)" node frontend/e2e/smoke.cjs
echo "ALL TESTS PASSED"
