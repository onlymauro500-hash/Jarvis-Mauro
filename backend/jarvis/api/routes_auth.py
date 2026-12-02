"""Owner account setup, login/logout, current user."""

from __future__ import annotations

import hmac
import threading
import time
from datetime import timedelta
from zoneinfo import available_timezones

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator

from jarvis import activity
from jarvis.api.deps import CSRF_COOKIE, SESSION_COOKIE, CurrentUser, current_user, get_config, get_conn
from jarvis.config import Config
from jarvis.security import MIN_PASSWORD_LEN, hash_password, new_token, token_hash, verify_password

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

# Simple in-process brute-force throttle: max 5 failures per (ip, email) per 15 minutes.
_FAILS: dict[tuple[str, str], list[float]] = {}
_FAILS_LOCK = threading.Lock()
_WINDOW_S, _MAX_FAILS = 900, 5


def _throttled(key: tuple[str, str]) -> bool:
    now = time.monotonic()
    with _FAILS_LOCK:
        recent = [t for t in _FAILS.get(key, []) if now - t < _WINDOW_S]
        _FAILS[key] = recent
        return len(recent) >= _MAX_FAILS


def _note_fail(key: tuple[str, str]) -> None:
    with _FAILS_LOCK:
        _FAILS.setdefault(key, []).append(time.monotonic())


EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class SetupIn(BaseModel):
    email: str = Field(pattern=EMAIL_PATTERN, max_length=254)
    display_name: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=MIN_PASSWORD_LEN, max_length=256)
    timezone: str = "Europe/Madrid"
    setup_token: str | None = None

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: str) -> str:
        if v not in available_timezones():
            raise ValueError("unknown timezone")
        return v


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


def _user_out(u: dict | CurrentUser) -> dict:
    g = u.get if isinstance(u, dict) else lambda k: getattr(u, k)
    return {"id": str(g("id")), "email": g("email"), "display_name": g("display_name"),
            "timezone": g("timezone"), "locale": g("locale")}


def _start_session(conn: psycopg.Connection, response: Response, request: Request, cfg: Config, user_id) -> str:
    token, csrf = new_token(), new_token()
    conn.execute(
        "INSERT INTO sessions (user_id, token_hash, csrf_token, user_agent, expires_at) "
        "VALUES (%s, %s, %s, %s, now() + %s)",
        (user_id, token_hash(token), csrf, request.headers.get("user-agent", "")[:300], timedelta(days=cfg.session_days)),
    )
    max_age = cfg.session_days * 86400
    response.set_cookie(SESSION_COOKIE, token, max_age=max_age, httponly=True, secure=cfg.cookie_secure,
                        samesite="lax", path="/")
    # Readable by JS on purpose (double-submit CSRF); useless without the httpOnly session cookie.
    response.set_cookie(CSRF_COOKIE, csrf, max_age=max_age, httponly=False, secure=cfg.cookie_secure,
                        samesite="strict", path="/")
    return csrf


@router.get("/status")
def status(request: Request, conn: psycopg.Connection = Depends(get_conn), cfg: Config = Depends(get_config)):
    has_user = conn.execute("SELECT EXISTS (SELECT 1 FROM users) AS e").fetchone()["e"]
    user = None
    if has_user and request.cookies.get(SESSION_COOKIE):
        try:
            user = _user_out(current_user(request, conn))
        except HTTPException:
            user = None
    return {"setup_required": not has_user, "setup_token_required": bool(cfg.setup_token), "user": user,
            "mode": "demo" if cfg.embedded_workers else "standard"}


@router.post("/setup", status_code=201)
def setup(body: SetupIn, request: Request, response: Response,
          conn: psycopg.Connection = Depends(get_conn), cfg: Config = Depends(get_config)):
    if cfg.setup_token and not hmac.compare_digest(body.setup_token or "", cfg.setup_token):
        raise HTTPException(403, "invalid setup token")
    conn.execute("LOCK TABLE users IN EXCLUSIVE MODE")
    if conn.execute("SELECT EXISTS (SELECT 1 FROM users) AS e").fetchone()["e"]:
        raise HTTPException(409, "owner account already exists")
    user = conn.execute(
        "INSERT INTO users (email, display_name, password_hash, timezone) VALUES (%s, %s, %s, %s) RETURNING *",
        (body.email, body.display_name.strip(), hash_password(body.password), body.timezone),
    ).fetchone()
    conn.execute("INSERT INTO settings (user_id) VALUES (%s)", (user["id"],))
    csrf = _start_session(conn, response, request, cfg, user["id"])
    activity.record(conn, user["id"], "user", "account.created")
    return {"user": _user_out(user), "csrf_token": csrf}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response,
          conn: psycopg.Connection = Depends(get_conn), cfg: Config = Depends(get_config)):
    key = (request.client.host if request.client else "?", body.email.lower())
    if _throttled(key):
        raise HTTPException(429, "too many attempts, try again later")
    user = conn.execute("SELECT * FROM users WHERE lower(email) = lower(%s)", (body.email,)).fetchone()
    if user is None or not verify_password(body.password, user["password_hash"]):
        _note_fail(key)
        raise HTTPException(401, "invalid email or password")
    csrf = _start_session(conn, response, request, cfg, user["id"])
    activity.record(conn, user["id"], "user", "auth.login", {"ip": key[0]})
    return {"user": _user_out(user), "csrf_token": csrf}


@router.post("/logout")
def logout(response: Response, user: CurrentUser = Depends(current_user), conn: psycopg.Connection = Depends(get_conn)):
    conn.execute("DELETE FROM sessions WHERE id = %s", (user.session_id,))
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: CurrentUser = Depends(current_user)):
    return _user_out(user)
