# JARVIS

Personal AI assistant: web app (PWA) + always-on cloud core with autonomous workers.

- Architecture & decisions: `docs/ARCHITECTURE.md`
- Truthful status of every phase: `docs/ROADMAP.md`

## Run locally
Requirements: Python 3.13, Node 22, PostgreSQL 16, `uv`.

```bash
scripts/setup.sh                                  # project-local deps only
createdb jarvis && createdb jarvis_test           # role jarvis/jarvis by default
scripts/dev.sh                                    # API + worker + scheduler on http://127.0.0.1:8000
```

The first visit asks you to create the owner account (only possible once).

## Processes
| Process | Command | Count |
|---|---|---|
| API (serves the web app) | `python -m uvicorn --factory jarvis.api.app:app_factory` | 1+ |
| Worker | `python -m jarvis.worker` | 1..N |
| Scheduler | `python -m jarvis.scheduler` | exactly 1 |

## Configuration (environment variables, never committed)
| Variable | Purpose |
|---|---|
| `JARVIS_ENV` | `development` / `production` |
| `JARVIS_DATABASE_URL` | PostgreSQL URL |
| `JARVIS_MASTER_KEY` | 32-byte base64 key that encrypts third-party tokens (required in production). Generate: `python -c "from jarvis.security import SecretBox; print(SecretBox.generate_key())"` |
| `JARVIS_SETUP_TOKEN` | one-time code needed to create the owner account (required in production) |
| `JARVIS_COOKIE_SECURE` | `1` behind HTTPS (forced in production) |

## Tests
`scripts/test_all.sh` — backend (pytest, real PostgreSQL), frontend (Vitest + typecheck), browser E2E (Playwright + Chromium) against the real three-process stack.

## Free trial deployment (Render) — "modo prueba"
`render.yaml` is a Render Blueprint: one free web service (Docker) + one free PostgreSQL.
Because free web services sleep, `JARVIS_EMBEDDED_WORKERS=1` runs the worker and scheduler as threads
inside the web process; jobs stay in PostgreSQL and run late after a wake-up (the UI shows a notice).
Render's free database is temporary (see Render's current limits). Not the final production setup.

1. Render dashboard → New → Blueprint → connect the GitHub repo `onlymauro500-hash/Jarvis-Mauro`.
2. Apply. Render generates `JARVIS_MASTER_KEY` and `JARVIS_SETUP_TOKEN`.
3. Open the service URL, copy `JARVIS_SETUP_TOKEN` from the service's Environment tab and create the owner account.
