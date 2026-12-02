"""Append-only activity log (what the user and JARVIS did)."""

from __future__ import annotations

import psycopg
from psycopg.types.json import Jsonb


def record(conn: psycopg.Connection, user_id, actor: str, action: str, detail: dict | None = None) -> None:
    conn.execute(
        "INSERT INTO activity_log (user_id, actor, action, detail) VALUES (%s, %s, %s, %s)",
        (user_id, actor, action, Jsonb(detail or {})),
    )
