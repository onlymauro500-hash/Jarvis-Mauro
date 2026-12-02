# Dependencies requested (project-local, pinned, free/open-source)

Nothing global. Python deps go into `backend/.venv` (uv), JS deps into `frontend/node_modules`.

## Backend (Python)
| Package | Why |
|---|---|
| fastapi, uvicorn[standard], pydantic | API server, WebSocket, validation |
| psycopg[binary] 3 | PostgreSQL driver (data + job queue) |
| httpx | calls to LLM / voice / search / Google APIs |
| cryptography | AES-GCM encryption of OAuth tokens |
| pywebpush | Web Push notifications (VAPID) |
| pytest, pytest-asyncio | tests |

## Frontend (JS)
| Package | Why |
|---|---|
| react, react-dom | UI |
| vite, @vitejs/plugin-react, typescript | build |
| vitest, @testing-library/react, jsdom | tests |

## Later phases (asked again when reached)
- onnxruntime-web + openWakeWord model files (~10 MB) — browser wake word (Phase 6)
- Mac helper: openwakeword, sounddevice (on the owner's Mac, Phase 6)
