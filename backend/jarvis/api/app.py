"""FastAPI application: API under /api/v1, built SPA served from the same origin."""

from __future__ import annotations

import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

from jarvis import db, scheduler, worker
from jarvis.api import routes_auth, routes_misc, routes_tasks
from jarvis.config import Config

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; "
    "media-src 'self' blob:; worker-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
)


def create_app(cfg: Config | None = None, *, run_migrations: bool = True) -> FastAPI:
    cfg = cfg or Config.from_env()
    if run_migrations:
        db.migrate(cfg.database_url)
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        stop = threading.Event()
        threads: list[threading.Thread] = []
        if cfg.embedded_workers:
            threads = [
                threading.Thread(target=scheduler.loop, args=(cfg.database_url, stop), name="jarvis-scheduler", daemon=True),
                threading.Thread(target=worker.loop, args=(cfg.database_url, worker.default_worker_id() + ":embedded", stop),
                                 name="jarvis-worker", daemon=True),
            ]
            for t in threads:
                t.start()
        yield
        stop.set()
        for t in threads:
            t.join(timeout=10)

    app = FastAPI(
        lifespan=lifespan,
        title="JARVIS Core",
        version="0.1.0",
        docs_url=None if cfg.is_production else "/api/docs",
        redoc_url=None,
        openapi_url=None if cfg.is_production else "/api/openapi.json",
    )
    app.state.config = cfg

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("Content-Security-Policy", CSP)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Permissions-Policy"] = "camera=(), geolocation=(), microphone=(self)"
        if cfg.cookie_secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/v1/health")
    def health():
        with db.connect(cfg.database_url) as conn:
            conn.execute("SELECT 1")
        return {"status": "ok", "version": app.version}

    app.include_router(routes_auth.router)
    app.include_router(routes_tasks.router)
    app.include_router(routes_misc.router)

    dist = Path(cfg.frontend_dist).resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": "not found"}, status_code=404)
        if not (dist / "index.html").is_file():
            return JSONResponse({"detail": "frontend not built (run scripts/build.sh)"}, status_code=503)
        target = (dist / path).resolve()
        if path and target.is_file() and dist in target.parents:
            headers = {"Cache-Control": "public, max-age=31536000, immutable"} if "/assets/" in f"/{path}" else {}
            if path == "sw.js":
                headers = {"Cache-Control": "no-cache"}
            return FileResponse(target, headers=headers)
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})

    return app


def app_factory() -> FastAPI:
    """Entry point for uvicorn:  uvicorn --factory jarvis.api.app:app_factory"""
    return create_app()
