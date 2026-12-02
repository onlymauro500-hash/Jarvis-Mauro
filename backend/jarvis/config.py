"""Runtime configuration, read from environment variables only (never from Git)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Config:
    env: str = "development"
    database_url: str = "postgresql://jarvis:jarvis@127.0.0.1:5432/jarvis"
    # 32-byte key, base64. Encrypts third-party tokens at rest. Required outside development.
    master_key: str | None = None
    # One-time token required to create the owner account. Required outside development.
    setup_token: str | None = None
    session_days: int = 30
    cookie_secure: bool = False
    # Demo mode for free hosting: worker + scheduler run as threads inside the API process.
    # Jobs still persist in PostgreSQL; while the host sleeps they wait and run late on wake-up.
    embedded_workers: bool = False
    frontend_dist: str = field(
        default_factory=lambda: os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist")
    )

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @classmethod
    def from_env(cls) -> "Config":
        env = os.environ.get("JARVIS_ENV", "development")
        cfg = cls(
            env=env,
            database_url=os.environ.get("JARVIS_DATABASE_URL", cls.database_url),
            master_key=os.environ.get("JARVIS_MASTER_KEY") or None,
            setup_token=os.environ.get("JARVIS_SETUP_TOKEN") or None,
            session_days=int(os.environ.get("JARVIS_SESSION_DAYS", "30")),
            cookie_secure=os.environ.get("JARVIS_COOKIE_SECURE", "1" if env == "production" else "0") == "1",
            embedded_workers=os.environ.get("JARVIS_EMBEDDED_WORKERS", "0") == "1",
            **({"frontend_dist": os.environ["JARVIS_FRONTEND_DIST"]} if "JARVIS_FRONTEND_DIST" in os.environ else {}),
        )
        if cfg.is_production:
            missing = [n for n, v in (("JARVIS_MASTER_KEY", cfg.master_key), ("JARVIS_SETUP_TOKEN", cfg.setup_token)) if not v]
            if missing:
                raise RuntimeError(f"Missing required production settings: {', '.join(missing)}")
            if not cfg.cookie_secure:
                raise RuntimeError("JARVIS_COOKIE_SECURE must be 1 in production")
        return cfg
