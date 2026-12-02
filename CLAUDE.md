# JARVIS — permanent instructions

Personal AI assistant: React PWA + always-on Python cloud core (API, workers, scheduler) on PostgreSQL.
Architecture: `docs/ARCHITECTURE.md`. Truthful status: `docs/ROADMAP.md` (keep it honest).

## Communication
- Talk to the owner (Mauro) in **Spanish**, simply; they are a beginner. Ask one question at a time.
- Code, identifiers and technical docs in **English**.

## Hard rules
- No functionality simulated, no buttons without a working backend path, no fake data or sources.
- No installs beyond the pinned `backend/requirements*.txt` and `frontend/package.json` without approval.
- No paid services, subscriptions or deployments without explicit approval. Never claim something is deployed unless it is.
- No secrets in Git or in the frontend. Config via `JARVIS_*` env vars; third-party tokens encrypted with `SecretBox`.
- Every user-owned query is scoped by `user_id`.
- Long work runs as jobs in the Postgres queue (`backend/jarvis/jobs`), never in a browser tab.
- Irreversible external actions (email, payments, purchases, deletions, sharing personal data) always require owner approval.
- Don't mark a module complete until implemented and tested. Run `scripts/test_all.sh` after changes.

## Commands
- Setup: `scripts/setup.sh` · Run: `scripts/dev.sh` → http://127.0.0.1:8000 · Tests: `scripts/test_all.sh`
- Local PostgreSQL: role `jarvis`/`jarvis`, databases `jarvis`, `jarvis_test`, `jarvis_e2e`.
