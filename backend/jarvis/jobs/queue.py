"""Persistent job queue on PostgreSQL.

- enqueue: idempotent with `idempotency_key`.
- claim: `FOR UPDATE SKIP LOCKED` so many workers never take the same job; a lease is set.
- heartbeat/progress: extends the lease while a long job runs.
- fail: exponential backoff until `max_attempts`, then `dead` (kept for inspection).
- recover_expired: jobs whose worker died (lease expired) go back to the queue.
"""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

LEASE = timedelta(minutes=2)
BACKOFF_BASE_S = 10
BACKOFF_MAX_S = 3600


def backoff_seconds(attempts: int) -> int:
    return min(BACKOFF_BASE_S * 2 ** max(attempts - 1, 0), BACKOFF_MAX_S)


def log_event(conn: psycopg.Connection, job_id: UUID, message: str, level: str = "info") -> None:
    conn.execute("INSERT INTO job_events (job_id, level, message) VALUES (%s, %s, %s)", (job_id, level, message))


def enqueue(
    conn: psycopg.Connection,
    job_type: str,
    payload: dict[str, Any] | None = None,
    *,
    user_id: UUID | str | None = None,
    title: str = "",
    run_at=None,
    max_attempts: int = 5,
    idempotency_key: str | None = None,
) -> dict:
    row = conn.execute(
        """
        INSERT INTO jobs (user_id, type, title, payload, run_at, max_attempts, idempotency_key)
        VALUES (%s, %s, %s, %s, coalesce(%s, now()), %s, %s)
        ON CONFLICT (idempotency_key) DO NOTHING
        RETURNING *
        """,
        (user_id, job_type, title, Jsonb(payload or {}), run_at, max_attempts, idempotency_key),
    ).fetchone()
    if row is None:  # duplicate idempotency key -> return the existing job
        return conn.execute("SELECT * FROM jobs WHERE idempotency_key = %s", (idempotency_key,)).fetchone()
    log_event(conn, row["id"], "queued")
    return row


def claim(conn: psycopg.Connection, worker_id: str, job_types: list[str] | None = None) -> dict | None:
    row = conn.execute(
        """
        UPDATE jobs SET status = 'running', attempts = attempts + 1, locked_by = %(w)s,
               lease_until = now() + %(lease)s, started_at = coalesce(started_at, now())
        WHERE id = (
            SELECT id FROM jobs
            WHERE status = 'queued' AND run_at <= now()
              AND (%(types)s::text[] IS NULL OR type = ANY(%(types)s::text[]))
            ORDER BY run_at
            FOR UPDATE SKIP LOCKED
            LIMIT 1
        )
        RETURNING *
        """,
        {"w": worker_id, "lease": LEASE, "types": job_types},
    ).fetchone()
    if row:
        log_event(conn, row["id"], f"started by {worker_id} (attempt {row['attempts']})")
    return row


def heartbeat(conn: psycopg.Connection, job_id: UUID, worker_id: str,
              progress: float | None = None, message: str | None = None) -> bool:
    """Extend the lease. Returns False if cancellation was requested or the lease was lost."""
    row = conn.execute(
        """
        UPDATE jobs SET lease_until = now() + %s,
               progress = coalesce(%s, progress), progress_message = coalesce(%s, progress_message)
        WHERE id = %s AND status = 'running' AND locked_by = %s
        RETURNING cancel_requested
        """,
        (LEASE, progress, message, job_id, worker_id),
    ).fetchone()
    return bool(row) and not row["cancel_requested"]


def complete(conn: psycopg.Connection, job_id: UUID, worker_id: str, result: dict | None) -> None:
    conn.execute(
        """
        UPDATE jobs SET status = 'succeeded', progress = 1, result = %s, finished_at = now(),
               lease_until = NULL, last_error = NULL
        WHERE id = %s AND locked_by = %s AND status = 'running'
        """,
        (Jsonb(result or {}), job_id, worker_id),
    )
    log_event(conn, job_id, "succeeded")


def fail(conn: psycopg.Connection, job_id: UUID, worker_id: str, error: str, *, permanent: bool = False) -> str:
    """Record a failure; schedule a retry or mark dead. Returns the new status."""
    job = conn.execute(
        "SELECT attempts, max_attempts FROM jobs WHERE id = %s AND locked_by = %s AND status = 'running' FOR UPDATE",
        (job_id, worker_id),
    ).fetchone()
    if job is None:
        return "lost"
    error = error[:4000]
    if permanent or job["attempts"] >= job["max_attempts"]:
        conn.execute(
            "UPDATE jobs SET status = 'dead', last_error = %s, finished_at = now(), lease_until = NULL WHERE id = %s",
            (error, job_id),
        )
        log_event(conn, job_id, f"dead: {error}", "error")
        return "dead"
    delay = backoff_seconds(job["attempts"])
    conn.execute(
        """
        UPDATE jobs SET status = 'queued', last_error = %s, lease_until = NULL, locked_by = NULL,
               run_at = now() + make_interval(secs => %s)
        WHERE id = %s
        """,
        (error, delay, job_id),
    )
    log_event(conn, job_id, f"retry in {delay}s: {error}", "warning")
    return "queued"


def mark_cancelled(conn: psycopg.Connection, job_id: UUID) -> None:
    conn.execute(
        "UPDATE jobs SET status = 'cancelled', finished_at = now(), lease_until = NULL WHERE id = %s",
        (job_id,),
    )
    log_event(conn, job_id, "cancelled")


def request_cancel(conn: psycopg.Connection, job_id: UUID, user_id) -> str | None:
    """Queued jobs are cancelled at once; running jobs are flagged and stop at their next heartbeat."""
    job = conn.execute(
        "SELECT status FROM jobs WHERE id = %s AND user_id = %s FOR UPDATE", (job_id, user_id)
    ).fetchone()
    if job is None:
        return None
    if job["status"] == "queued":
        mark_cancelled(conn, job_id)
        return "cancelled"
    if job["status"] == "running":
        conn.execute("UPDATE jobs SET cancel_requested = true WHERE id = %s", (job_id,))
        log_event(conn, job_id, "cancel requested")
        return "cancelling"
    return job["status"]


def retry_dead(conn: psycopg.Connection, job_id: UUID, user_id) -> bool:
    row = conn.execute(
        """
        UPDATE jobs SET status = 'queued', attempts = 0, run_at = now(), last_error = NULL,
               finished_at = NULL, locked_by = NULL, cancel_requested = false
        WHERE id = %s AND user_id = %s AND status IN ('dead', 'cancelled')
        RETURNING id
        """,
        (job_id, user_id),
    ).fetchone()
    if row:
        log_event(conn, job_id, "manually re-queued")
    return bool(row)


def recover_expired(conn: psycopg.Connection) -> int:
    """Re-queue running jobs whose lease expired (worker crashed or was killed)."""
    rows = conn.execute(
        """
        UPDATE jobs SET
            status = CASE WHEN attempts >= max_attempts THEN 'dead' ELSE 'queued' END,
            finished_at = CASE WHEN attempts >= max_attempts THEN now() END,
            last_error = 'worker lease expired', lease_until = NULL, locked_by = NULL, run_at = now()
        WHERE status = 'running' AND lease_until < now()
        RETURNING id, status
        """
    ).fetchall()
    for r in rows:
        log_event(conn, r["id"], f"lease expired -> {r['status']}", "warning")
    return len(rows)


def to_public(job: dict) -> dict:
    """Serialisable view for the API (payload kept, internals hidden)."""
    keys = ("id", "type", "title", "status", "progress", "progress_message", "attempts", "max_attempts",
            "run_at", "created_at", "started_at", "finished_at", "last_error", "result", "cancel_requested")
    out = {k: job.get(k) for k in keys}
    out["retrying"] = job.get("status") == "queued" and job.get("attempts", 0) > 0
    return json.loads(json.dumps(out, default=str))
