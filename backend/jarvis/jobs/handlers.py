"""Job handlers. Each handler receives a JobContext and returns a JSON-able result dict.

Raise `PermanentError` for failures that must not be retried (bad payload, missing row);
any other exception is retried with backoff.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import psycopg

from jarvis import activity
from jarvis.jobs import queue


class PermanentError(Exception):
    pass


class Cancelled(Exception):
    pass


@dataclass
class JobContext:
    conn: psycopg.Connection  # autocommit connection owned by the worker
    job: dict
    worker_id: str

    @property
    def payload(self) -> dict[str, Any]:
        return self.job["payload"]

    def progress(self, fraction: float, message: str = "") -> None:
        """Report progress; also extends the lease. Raises Cancelled if the owner cancelled."""
        if not queue.heartbeat(self.conn, self.job["id"], self.worker_id, max(0.0, min(1.0, fraction)), message):
            raise Cancelled()
        if message:
            queue.log_event(self.conn, self.job["id"], message)


Handler = Callable[[JobContext], dict]
HANDLERS: dict[str, Handler] = {}


def handler(job_type: str):
    def deco(fn: Handler) -> Handler:
        HANDLERS[job_type] = fn
        return fn
    return deco


@handler("reminder.deliver")
def deliver_reminder(ctx: JobContext) -> dict:
    """Deliver a due reminder as an in-app notification (Web Push is added in Phase 10)."""
    rid = ctx.payload.get("reminder_id")
    with ctx.conn.transaction():
        rem = ctx.conn.execute(
            "SELECT * FROM reminders WHERE id = %s FOR UPDATE", (rid,)
        ).fetchone()
        if rem is None:
            raise PermanentError(f"reminder {rid} not found")
        if rem["status"] in ("delivered", "cancelled"):
            return {"skipped": rem["status"]}  # idempotent on retry
        note = ctx.conn.execute(
            "INSERT INTO notifications (user_id, kind, title, body, link) VALUES (%s, 'reminder', %s, '', %s) RETURNING id",
            (rem["user_id"], rem["text"], f"/tasks?reminder={rem['id']}"),
        ).fetchone()
        ctx.conn.execute(
            "UPDATE reminders SET status = 'delivered', delivered_at = now() WHERE id = %s", (rid,)
        )
        activity.record(ctx.conn, rem["user_id"], "jarvis", "reminder.delivered", {"reminder_id": rid})
    return {"notification_id": note["id"], "channels": ["in_app"]}
