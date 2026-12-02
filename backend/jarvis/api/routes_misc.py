"""Jobs, notifications, activity, settings and the dashboard summary."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from jarvis import activity
from jarvis.api.deps import CurrentUser, current_user, get_conn
from jarvis.jobs import queue

router = APIRouter(prefix="/api/v1", tags=["core"])


# ---------- jobs ----------

@router.get("/jobs")
def list_jobs(status: Literal["active", "finished", "all"] = "all",
              user: CurrentUser = Depends(current_user), conn: psycopg.Connection = Depends(get_conn)):
    rows = conn.execute(
        """
        SELECT * FROM jobs WHERE user_id = %s
          AND (%s = 'all'
               OR (%s = 'active' AND status IN ('queued', 'running'))
               OR (%s = 'finished' AND status IN ('succeeded', 'dead', 'cancelled')))
        ORDER BY created_at DESC LIMIT 200
        """,
        (user.id, status, status, status),
    ).fetchall()
    return [queue.to_public(r) for r in rows]


def _job_or_404(conn, user: CurrentUser, job_id: UUID) -> dict:
    row = conn.execute("SELECT * FROM jobs WHERE id = %s AND user_id = %s", (job_id, user.id)).fetchone()
    if row is None:
        raise HTTPException(404, "job not found")
    return row


@router.get("/jobs/{job_id}")
def get_job(job_id: UUID, user: CurrentUser = Depends(current_user), conn: psycopg.Connection = Depends(get_conn)):
    job = _job_or_404(conn, user, job_id)
    events = conn.execute(
        "SELECT at, level, message FROM job_events WHERE job_id = %s ORDER BY id", (job_id,)
    ).fetchall()
    return {**queue.to_public(job), "events": events}


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: UUID, user: CurrentUser = Depends(current_user), conn: psycopg.Connection = Depends(get_conn)):
    result = queue.request_cancel(conn, job_id, user.id)
    if result is None:
        raise HTTPException(404, "job not found")
    activity.record(conn, user.id, "user", "job.cancel", {"job_id": str(job_id), "result": result})
    return {"status": result}


@router.post("/jobs/{job_id}/retry")
def retry_job(job_id: UUID, user: CurrentUser = Depends(current_user), conn: psycopg.Connection = Depends(get_conn)):
    if not queue.retry_dead(conn, job_id, user.id):
        raise HTTPException(409, "only failed or cancelled jobs can be retried")
    activity.record(conn, user.id, "user", "job.retry", {"job_id": str(job_id)})
    return {"status": "queued"}


# ---------- notifications ----------

@router.get("/notifications")
def list_notifications(user: CurrentUser = Depends(current_user), conn: psycopg.Connection = Depends(get_conn)):
    return conn.execute(
        "SELECT * FROM notifications WHERE user_id = %s ORDER BY created_at DESC LIMIT 100", (user.id,)
    ).fetchall()


@router.post("/notifications/read-all")
def read_all(user: CurrentUser = Depends(current_user), conn: psycopg.Connection = Depends(get_conn)):
    n = conn.execute(
        "UPDATE notifications SET read_at = now() WHERE user_id = %s AND read_at IS NULL", (user.id,)
    ).rowcount
    return {"updated": n}


# ---------- activity ----------

@router.get("/activity")
def list_activity(user: CurrentUser = Depends(current_user), conn: psycopg.Connection = Depends(get_conn)):
    return conn.execute(
        "SELECT id, at, actor, action, detail FROM activity_log WHERE user_id = %s ORDER BY at DESC, id DESC LIMIT 200",
        (user.id,),
    ).fetchall()


# ---------- settings ----------

class SettingsIn(BaseModel):
    """Whitelisted, validated preferences. Integrations/keys are configured elsewhere, never here.

    Only settings that already have an effect are accepted; new ones are added with their module.
    """

    display_name: str | None = Field(default=None, min_length=1, max_length=80)
    timezone: str | None = None
    theme_motion: Literal["full", "reduced"] | None = None


SETTINGS_DEFAULTS: dict[str, Any] = {
    "theme_motion": "full",
}


@router.get("/settings")
def get_settings(user: CurrentUser = Depends(current_user), conn: psycopg.Connection = Depends(get_conn)):
    row = conn.execute("SELECT data FROM settings WHERE user_id = %s", (user.id,)).fetchone()
    data = {**SETTINGS_DEFAULTS, **(row["data"] if row else {})}
    return {**data, "display_name": user.display_name, "timezone": user.timezone}


@router.put("/settings")
def put_settings(body: SettingsIn, user: CurrentUser = Depends(current_user),
                 conn: psycopg.Connection = Depends(get_conn)):
    from zoneinfo import available_timezones

    changes = body.model_dump(exclude_none=True)
    if "timezone" in changes and changes["timezone"] not in available_timezones():
        raise HTTPException(422, "unknown timezone")
    profile = {k: changes.pop(k) for k in ("display_name", "timezone") if k in changes}
    if profile:
        sets = ", ".join(f"{k} = %({k})s" for k in profile)
        conn.execute(f"UPDATE users SET {sets} WHERE id = %(id)s", {**profile, "id": user.id})
    if changes:
        conn.execute(
            """
            INSERT INTO settings (user_id, data) VALUES (%s, %s)
            ON CONFLICT (user_id) DO UPDATE SET data = settings.data || EXCLUDED.data, updated_at = now()
            """,
            (user.id, Jsonb(changes)),
        )
    activity.record(conn, user.id, "user", "settings.updated", {"fields": sorted([*profile, *changes])})
    for k, v in profile.items():
        setattr(user, k, v)
    return get_settings(user, conn)


# ---------- dashboard ----------

@router.get("/dashboard")
def dashboard(user: CurrentUser = Depends(current_user), conn: psycopg.Connection = Depends(get_conn)):
    """Everything the Home screen shows, computed in the user's timezone, in one round trip."""
    tz = user.timezone
    today_tasks = conn.execute(
        """
        SELECT * FROM tasks WHERE user_id = %(u)s AND status = 'open'
          AND due_at IS NOT NULL AND (due_at AT TIME ZONE %(tz)s)::date <= (now() AT TIME ZONE %(tz)s)::date
        ORDER BY due_at LIMIT 50
        """,
        {"u": user.id, "tz": tz},
    ).fetchall()
    open_count = conn.execute(
        "SELECT count(*) AS n FROM tasks WHERE user_id = %s AND status = 'open'", (user.id,)
    ).fetchone()["n"]
    upcoming_reminders = conn.execute(
        "SELECT * FROM reminders WHERE user_id = %s AND status IN ('scheduled','queued') ORDER BY remind_at LIMIT 5",
        (user.id,),
    ).fetchall()
    active_jobs = conn.execute(
        "SELECT * FROM jobs WHERE user_id = %s AND status IN ('queued','running') ORDER BY created_at DESC LIMIT 10",
        (user.id,),
    ).fetchall()
    notifications = conn.execute(
        "SELECT * FROM notifications WHERE user_id = %s ORDER BY created_at DESC LIMIT 5", (user.id,)
    ).fetchall()
    unread = conn.execute(
        "SELECT count(*) AS n FROM notifications WHERE user_id = %s AND read_at IS NULL", (user.id,)
    ).fetchone()["n"]
    prefs = conn.execute("SELECT data FROM settings WHERE user_id = %s", (user.id,)).fetchone()
    return {
        "user": {"display_name": user.display_name, "timezone": tz},
        "preferences": {**SETTINGS_DEFAULTS, **(prefs["data"] if prefs else {})},
        "tasks_due": today_tasks,
        "open_task_count": open_count,
        "upcoming_reminders": upcoming_reminders,
        "active_jobs": [queue.to_public(j) for j in active_jobs],
        "notifications": notifications,
        "unread_notifications": unread,
        # Honest integration state: nothing is connected until the owner connects it.
        "integrations": {"google_calendar": "not_connected", "ai_provider": "not_configured", "voice": "not_configured"},
    }
