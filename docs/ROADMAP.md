# JARVIS — Roadmap and truthful status

Legend: ✅ done & tested · 🟡 partly done (what exists is tested) · ⏳ not started · ⛔ blocked

| # | Phase | Status | What exists / what's missing |
|---|---|---|---|
| 1 | Audit & architecture | ✅ | `docs/ARCHITECTURE.md`. |
| 2 | Frontend | 🟡 | Done: PWA shell (manifest, icons, service worker), login/setup, sidebar with 8 sections, Home dashboard (clock, greeting, animated core driven by real state, today's tasks, reminders, jobs, notifications, quick add), Tasks & reminders, History (jobs + event log + activity, cancel/retry), Settings (name, timezone, motion). Responsive desktop/mobile. Missing: Assistant/Calendar/Research/Memory screens (depend on their phases; shown as clearly labelled "en construcción", no fake controls). |
| 3 | Backend | 🟡 | Done: FastAPI, PostgreSQL schema + migrations, owner setup (one-time, setup token in prod), scrypt passwords, server sessions (httpOnly cookie, hashed tokens), CSRF, login throttling, per-user data isolation, security headers, activity log, AES-GCM secret box. Missing: WebSocket channel (Phase 4), passkeys (later). |
| 4 | AI engine | ⏳ | Needs owner's LLM API key. |
| 5 | Voice | ⏳ | Needs TTS/STT key (ElevenLabs connector must be reconnected with more permissions to check plan). |
| 6 | Wake word | ⏳ | openWakeWord `hey_jarvis`. |
| 7 | Cloud workers | 🟡 | Done: Postgres queue (SKIP LOCKED), leases + heartbeat, retries with exponential backoff, dead state, crash recovery, cooperative cancel, manual retry, idempotent enqueue, job events, cron schedules with timezone/DST, scheduler + worker processes. First real job: reminder delivery. Missing: research/briefing job types (Phases 10–11), metrics. |
| 8 | Calendar & reminders | 🟡 | Reminders done (delivered by the cloud with the browser closed, as in-app notifications). Google Calendar not started (needs OAuth client). |
| 9 | Memory | ⏳ | |
| 10 | Briefing & notifications | 🟡 | In-app notifications done. Web Push, briefing not started. |
| 11 | Research agent | ⏳ | |
| 12 | Security review | ⏳ | Security tests exist for auth/CSRF/isolation; full review pending. |
| 13 | Production deploy | ⏳ | Needs hosting approval (paid). Nothing is deployed. |

## Test inventory (all passing, 2026-12-02)
- Backend: 44 pytest tests (auth, CSRF, throttling, isolation, tasks, reminders, settings, queue concurrency, retries, recovery, cancel, schedules, cron incl. DST).
- Frontend: 8 Vitest tests + strict TypeScript.
- E2E: Chromium against API + worker + scheduler + PostgreSQL (setup → quick add → reminder delivered by worker → job history → deep link → PWA assets).

## Blockers / decisions pending
- GitHub: this session cannot create repositories (HTTP 403). Owner must create the private repo `jarvis`; until then the code lives only in this cloud container.
- AI provider key, voice provider key, Google OAuth client, hosting: each needs owner approval.
