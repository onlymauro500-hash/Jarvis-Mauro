# JARVIS — Roadmap and truthful status

Legend: ✅ done & tested · 🟡 in progress · ⏳ not started · ⛔ blocked (reason given)

| # | Phase | Status | Notes |
|---|---|---|---|
| 1 | Audit & architecture | 🟡 | Audit done; `docs/ARCHITECTURE.md` written. Awaiting approval of deps + GitHub repo. |
| 2 | Frontend (SPA, dashboard, PWA) | ⏳ | Needs approved npm deps. |
| 3 | Backend (API, auth, DB, persistence) | ⏳ | Needs approved Python deps. |
| 4 | AI engine (provider layer, tools) | ⏳ | Needs owner's LLM API key (paid, owner's account). |
| 5 | Voice (STT/TTS, conversation) | ⏳ | Needs TTS/STT key. |
| 6 | Wake word (web + Mac helper) | ⏳ | openWakeWord `hey_jarvis`. |
| 7 | Cloud workers (queue, retries, schedules, recovery) | ⏳ | Postgres queue. |
| 8 | Calendar & reminders | ⏳ | Needs Google OAuth client from owner. |
| 9 | Memory | ⏳ | FTS first, pgvector in prod. |
| 10 | Briefing & notifications | ⏳ | Web Push VAPID. |
| 11 | Research agent | ⏳ | Needs search provider. |
| 12 | Security review | ⏳ | |
| 13 | Production deploy | ⏳ | Needs hosting approval (paid). |

## Blockers / decisions pending
- GitHub: this session cannot create repositories (HTTP 403). Owner must create private repo `jarvis`.
- Project-local dependency installs need owner approval (list in `docs/DEPENDENCIES.md`).
