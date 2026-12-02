"""Shared FastAPI dependencies: DB connection per request and authenticated user."""

from __future__ import annotations

import hmac
from collections.abc import Iterator
from dataclasses import dataclass

import psycopg
from fastapi import Depends, HTTPException, Request

from jarvis import db
from jarvis.config import Config
from jarvis.security import token_hash

SESSION_COOKIE = "jarvis_session"
CSRF_COOKIE = "jarvis_csrf"
CSRF_HEADER = "x-csrf-token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def get_config(request: Request) -> Config:
    return request.app.state.config


def get_conn(cfg: Config = Depends(get_config)) -> Iterator[psycopg.Connection]:
    with db.connect(cfg.database_url) as conn:
        yield conn  # committed on normal exit, rolled back on exception


@dataclass
class CurrentUser:
    id: str
    email: str
    display_name: str
    timezone: str
    locale: str
    session_id: int


def current_user(request: Request, conn: psycopg.Connection = Depends(get_conn)) -> CurrentUser:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(401, "not authenticated")
    row = conn.execute(
        """
        SELECT s.id AS session_id, s.csrf_token, u.id, u.email, u.display_name, u.timezone, u.locale
        FROM sessions s JOIN users u ON u.id = s.user_id
        WHERE s.token_hash = %s AND s.expires_at > now()
        """,
        (token_hash(token),),
    ).fetchone()
    if row is None:
        raise HTTPException(401, "session expired")
    if request.method not in SAFE_METHODS:
        sent = request.headers.get(CSRF_HEADER, "")
        if not hmac.compare_digest(sent, row["csrf_token"]):
            raise HTTPException(403, "invalid CSRF token")
    conn.execute(
        "UPDATE sessions SET last_seen_at = now() WHERE id = %s AND last_seen_at < now() - interval '5 minutes'",
        (row["session_id"],),
    )
    return CurrentUser(str(row["id"]), row["email"], row["display_name"], row["timezone"], row["locale"], row["session_id"])
