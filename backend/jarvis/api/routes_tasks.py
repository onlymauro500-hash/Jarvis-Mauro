"""Tasks and reminders. All queries are scoped to the authenticated user."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AfterValidator, BaseModel, Field

from jarvis import activity
from jarvis.api.deps import CurrentUser, current_user, get_conn

router = APIRouter(prefix="/api/v1", tags=["tasks"])


def _aware(v: datetime) -> datetime:
    if v.tzinfo is None:
        raise ValueError("datetime must include a timezone offset")
    return v


AwareDT = Annotated[datetime, AfterValidator(_aware)]


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    notes: str = Field(default="", max_length=10000)
    priority: int = Field(default=2, ge=1, le=4)
    category: str = Field(default="", max_length=60)
    due_at: AwareDT | None = None



class TaskPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    notes: str | None = Field(default=None, max_length=10000)
    priority: int | None = Field(default=None, ge=1, le=4)
    category: str | None = Field(default=None, max_length=60)
    due_at: AwareDT | None = None
    clear_due: bool = False
    status: Literal["open", "done", "cancelled"] | None = None



class ReminderIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    remind_at: AwareDT
    task_id: int | None = None



def _task_or_404(conn, user: CurrentUser, task_id: int) -> dict:
    row = conn.execute("SELECT * FROM tasks WHERE id = %s AND user_id = %s", (task_id, user.id)).fetchone()
    if row is None:
        raise HTTPException(404, "task not found")
    return row


@router.get("/tasks")
def list_tasks(status: Literal["open", "done", "cancelled", "all"] = "open",
               user: CurrentUser = Depends(current_user), conn: psycopg.Connection = Depends(get_conn)):
    rows = conn.execute(
        """
        SELECT * FROM tasks WHERE user_id = %s AND (%s = 'all' OR status = %s)
        ORDER BY (status = 'open') DESC, due_at NULLS LAST, priority DESC, created_at DESC
        LIMIT 500
        """,
        (user.id, status, status),
    ).fetchall()
    return rows


@router.post("/tasks", status_code=201)
def create_task(body: TaskIn, user: CurrentUser = Depends(current_user), conn: psycopg.Connection = Depends(get_conn)):
    row = conn.execute(
        "INSERT INTO tasks (user_id, title, notes, priority, category, due_at) VALUES (%s,%s,%s,%s,%s,%s) RETURNING *",
        (user.id, body.title.strip(), body.notes, body.priority, body.category.strip(), body.due_at),
    ).fetchone()
    activity.record(conn, user.id, "user", "task.created", {"task_id": row["id"], "title": row["title"]})
    return row


@router.patch("/tasks/{task_id}")
def update_task(task_id: int, body: TaskPatch, user: CurrentUser = Depends(current_user),
                conn: psycopg.Connection = Depends(get_conn)):
    task = _task_or_404(conn, user, task_id)
    fields = body.model_dump(exclude_unset=True, exclude={"clear_due"})
    if body.clear_due:
        fields["due_at"] = None
    if "status" in fields:
        fields["completed_at"] = datetime.now(timezone.utc) if fields["status"] == "done" else None
    if not fields:
        return task
    sets = ", ".join(f"{k} = %({k})s" for k in fields)  # keys come from the pydantic model, not the client
    row = conn.execute(
        f"UPDATE tasks SET {sets}, updated_at = now() WHERE id = %(id)s AND user_id = %(uid)s RETURNING *",
        {**fields, "id": task_id, "uid": user.id},
    ).fetchone()
    activity.record(conn, user.id, "user", "task.updated", {"task_id": task_id, "fields": sorted(fields)})
    return row


@router.delete("/tasks/{task_id}")
def delete_task(task_id: int, user: CurrentUser = Depends(current_user), conn: psycopg.Connection = Depends(get_conn)):
    task = _task_or_404(conn, user, task_id)
    conn.execute("DELETE FROM tasks WHERE id = %s", (task_id,))
    activity.record(conn, user.id, "user", "task.deleted", {"task_id": task_id, "title": task["title"]})
    return {"ok": True}


@router.get("/reminders")
def list_reminders(include_past: bool = Query(False), user: CurrentUser = Depends(current_user),
                   conn: psycopg.Connection = Depends(get_conn)):
    return conn.execute(
        """
        SELECT * FROM reminders WHERE user_id = %s
          AND (%s OR status IN ('scheduled', 'queued'))
        ORDER BY remind_at LIMIT 500
        """,
        (user.id, include_past),
    ).fetchall()


@router.post("/reminders", status_code=201)
def create_reminder(body: ReminderIn, user: CurrentUser = Depends(current_user),
                    conn: psycopg.Connection = Depends(get_conn)):
    if body.task_id is not None:
        _task_or_404(conn, user, body.task_id)
    row = conn.execute(
        "INSERT INTO reminders (user_id, task_id, text, remind_at) VALUES (%s,%s,%s,%s) RETURNING *",
        (user.id, body.task_id, body.text.strip(), body.remind_at),
    ).fetchone()
    activity.record(conn, user.id, "user", "reminder.created", {"reminder_id": row["id"], "text": row["text"]})
    return row


@router.delete("/reminders/{reminder_id}")
def cancel_reminder(reminder_id: int, user: CurrentUser = Depends(current_user),
                    conn: psycopg.Connection = Depends(get_conn)):
    row = conn.execute(
        "UPDATE reminders SET status = 'cancelled' WHERE id = %s AND user_id = %s AND status IN ('scheduled','queued') RETURNING id",
        (reminder_id, user.id),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "reminder not found or already delivered")
    activity.record(conn, user.id, "user", "reminder.cancelled", {"reminder_id": reminder_id})
    return {"ok": True}
