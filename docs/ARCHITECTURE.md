# JARVIS — Architecture (Phase 1 decision record)

Status: **proposed, pending owner approval of dependencies and hosting**. Date: 2026-12-02.

## 1. Environment audit (cloud dev container)

| Tool | Version | Use |
|---|---|---|
| Python | 3.13 | backend, workers, scheduler |
| Node / npm / pnpm | 22 / 10 / 10 | frontend build only |
| PostgreSQL | 16 (no pgvector locally) | primary datastore + job queue |
| Redis | 7.0 | **not needed** (see §4) |
| Docker | 29 | production image build |
| uv | 0.11 | project-local Python venv |
| Chromium + Playwright | preinstalled | E2E tests |

Resources: 4 CPU, 15 GB RAM. Nothing is installed globally; all deps are project-local and pinned.

## 2. Guiding constraints

1. Real features only: a button without a working backend path is not shipped.
2. The backend works with the browser closed: all long work runs in **worker processes** fed by a
   **persistent queue in Postgres**.
3. Honest about platform limits (see §9).
4. Every external provider sits behind an interface (LLM, STT, TTS, search, calendar, push).
5. No secrets in the frontend or in Git. Third-party tokens encrypted at rest.
6. No paid service is enabled without the owner's explicit approval. Spending is metered and capped.

## 3. Topology

```
 Browser / PWA (React SPA)            Mac helper (Python, optional)
   │  HTTPS + WebSocket (cookie auth)    │  HTTPS + device token
   ▼                                     ▼
 ┌──────────────────── JARVIS CORE (FastAPI, 1 process) ─────────────────────┐
 │ auth · conversations · tasks · reminders · memory · research · settings   │
 │ approvals · costs · notifications · calendar · voice proxy (STT/TTS)      │
 │ serves the built SPA at the same origin (one URL, no CORS)                │
 └──────────────┬────────────────────────────────────────────────────────────┘
                │ SQL
        ┌───────▼────────┐        ┌──────────────────────────────┐
        │  PostgreSQL     │◄──────►│ WORKERS (N processes)        │
        │  data + jobs    │        │ claim jobs: SKIP LOCKED      │
        │  + FTS/pgvector │        │ research agent, briefing,    │
        └───────▲────────┘        │ reminders, calendar sync     │
                │                  └──────────────────────────────┘
        ┌───────┴────────┐
        │ SCHEDULER (1)   │ cron/rrule → enqueues jobs, requeues stuck jobs
        └─────────────────┘
```

Three process types from **one codebase and one Docker image**: `api`, `worker`, `scheduler`.

## 4. Key decisions and why

| Area | Decision | Rejected alternative | Reason |
|---|---|---|---|
| Backend | Python 3.13 + FastAPI + Pydantic | Node/TS + Express | Best AI/audio ecosystem; same stack the owner already runs (poker engine); one language for API + workers + Mac helper. |
| Frontend | React 18 + TypeScript + Vite SPA, served by FastAPI | Next.js | App is fully behind login → SSR/SEO add nothing. A SPA on the same origin as the API means one deploy, one URL, httpOnly cookie auth without CORS. Less to host and maintain. |
| Styling/motion | Hand-written CSS (tokens, glass, gradients) + Canvas/WebGL-free 2D canvas for the core and audio visualiser | Tailwind + Framer Motion | Zero extra deps; animations are few and bespoke (the core); full control of the look. Revisit if UI grows. |
| Queue | **Postgres job table** (`FOR UPDATE SKIP LOCKED`), leases, retries with exponential backoff, dead-letter state | Redis + BullMQ / Celery | One fewer service to pay for and operate; jobs are transactional with the data they produce; durable by default; plenty for a personal assistant (thousands of jobs/day). |
| Scheduling | Schedules stored in DB (cron + timezone), scheduler process enqueues idempotently | OS cron / cloud cron | Survives restarts, editable from Settings, visible in UI. |
| Real-time | WebSocket (chat streaming, agent state, voice) | SSE only | Voice needs bidirectional low-latency audio. |
| DB access | psycopg 3 + plain SQL + versioned migrations | SQLAlchemy ORM | Fewer abstractions, explicit queries, easy row-level user scoping. |
| Memory retrieval | Phase 9a: Postgres full-text search (es+en). Phase 9b: pgvector embeddings in production DB | Separate vector DB | Same database; pgvector is available on Supabase/Neon. |
| Auth | Email + password (scrypt, stdlib) → server sessions in DB, httpOnly/Secure/SameSite cookies, CSRF token; passkeys later | JWT in localStorage | Server sessions are revocable; nothing readable by JS. |
| Secrets at rest | AES-256-GCM (`cryptography`), key from `JARVIS_MASTER_KEY` env var | Plain columns | OAuth refresh tokens must not be readable from a DB dump. |

## 5. Provider layer (swappable from Settings)

| Capability | Interface | Default proposal | Alternatives | Notes |
|---|---|---|---|---|
| LLM | `LLMProvider.chat(messages, tools, stream)` | Anthropic Claude (strong tool use, long tasks) | OpenAI, others via adapter | Model per role: fast model for chat/routing, strongest model for research/reports. |
| Web search | `SearchProvider.search(q)` | Claude server-side web search tool (returns cited sources) | Brave Search API, Tavily | Sources stored per research; no source → claim labelled hypothesis. |
| TTS | `TTSProvider.stream(text, voice, speed)` | ElevenLabs (natural male voices, streaming, es/en) | OpenAI TTS, Azure Neural | Fallback: browser `speechSynthesis`, clearly labelled "basic voice". |
| STT | `STTProvider.stream(audio)` | ElevenLabs Scribe realtime or Deepgram (streaming, endpointing, es/en) | OpenAI transcribe | Audio is proxied by the backend → keys never reach the browser. |
| Wake word | local only | **openWakeWord** (has a pretrained `hey_jarvis` model; runs in-browser via ONNX/WASM and on Mac via Python) | Picovoice Porcupine (needs AccessKey; custom keyword via console) | Fully local, free. Model licence is non-commercial → fine for personal use. |
| Calendar | `CalendarProvider` | Google Calendar API via OAuth 2.0 | — | Owner creates a free Google Cloud OAuth client. |
| Push | Web Push (VAPID) | self-hosted VAPID keys | — | iPhone/iPad require the PWA installed to home screen (iOS ≥ 16.4). |

## 6. Data model (all rows carry `user_id`)

`users, sessions, devices` · `conversations, messages` · `memories (kind: fact|preference|project|decision|contact, source, sensitive flag, confirmed flag)` ·
`tasks (title, due_at, priority, category, status)` · `reminders (task_id?, remind_at, channel, delivered_at)` ·
`researches (goal, plan json, status, report_md, schedule_id?)` · `research_sources (url, title, retrieved_at, quote)` ·
`documents` · `jobs (id, type, payload, status, progress, attempts, run_at, lease_until, started_at, finished_at, error, result)` · `job_events` ·
`schedules (cron, tz, job_type, payload, enabled)` · `approvals (action, payload, status, decided_at)` ·
`integrations (provider, encrypted_tokens, scopes)` · `push_subscriptions` · `settings` · `usage_ledger (provider, model, units, cost_usd, job_id)` · `budgets` · `activity_log`.

Job states: `queued → running → succeeded | failed(retry_scheduled) → dead`; `cancelled`; a running job whose lease expires is re-queued by the scheduler (crash recovery).

## 7. Permissions

Every tool the agent can call declares a policy:
- `auto`: read calendar, search web, write notes/tasks/reminders, create research, summarise.
- `confirm`: create/modify/cancel calendar events, store a memory flagged sensitive.
- `always_confirm` (cannot be relaxed): send email, pay, buy, delete important data, share personal info, any irreversible external action.
A `confirm` call creates an `approvals` row and pauses the job until the owner decides in the UI or by voice.

## 8. Cost control

Each provider call writes a `usage_ledger` row (tokens / characters / seconds / searches × price table in config).
Budgets: monthly hard limit and per-research limit; at 80 % an alert, at 100 % paid calls are refused with status `BUDGET_EXCEEDED` (never silently degraded).

## 9. Platform limits (stated honestly)

- **Browser wake word** works only while a JARVIS tab/PWA window is open with mic permission. Browsers do not allow always-on listening with the tab closed.
- **Mac helper** (Phase 6) listens with the browser closed while the Mac is on and logged in; it needs macOS microphone permission. It cannot run while the Mac is off or asleep.
- **Morning briefing**: the cloud prepares it on time regardless of devices. Audio playback needs an open JARVIS window or the Mac helper; otherwise it arrives as a push notification with the text. JARVIS cannot wake a powered-off Mac.
- **Push on iPhone** requires installing the PWA to the home screen.

## 10. Hosting (requires owner approval — nothing contracted)

Needs: always-on API + worker + scheduler, Postgres with pgvector, HTTPS on a custom URL.

| Option | Est. monthly | Pros | Cons |
|---|---|---|---|
| A. Small VPS (e.g. Hetzner CX22) + Docker Compose (Caddy HTTPS, Postgres, app) | ~5 € | Cheapest, everything always on | Owner responsible for OS updates/backups (scripted). |
| B. Render: web + background worker + Postgres | ~20–25 $ | Managed, repo already has render.yaml experience | Free tier sleeps → unusable for workers. |
| C. Fly.io machines + Supabase Postgres (free tier) | ~5–10 $ | Managed DB with pgvector, backups | Two providers. |

Variable costs (owner's own API keys): LLM, TTS/STT, search. Estimated per research report: 0.20–2 $ depending on depth; shown live in the Costs panel.
