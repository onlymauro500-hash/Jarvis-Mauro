"""Scheduler process (run exactly one):  python -m jarvis.scheduler

Every tick it:
1. re-queues jobs whose worker lease expired (crash recovery);
2. enqueues delivery jobs for reminders that are due;
3. enqueues jobs for cron schedules that are due.
All enqueues are idempotent, so a restart or a duplicate scheduler cannot double-fire.
"""

from __future__ import annotations

import logging
import os
import signal
import threading
from datetime import datetime, timezone

from jarvis import db
from jarvis.config import Config
from jarvis.jobs import queue
from jarvis.jobs.cron import Cron

log = logging.getLogger("jarvis.scheduler")
TICK_S = float(os.environ.get("JARVIS_SCHEDULER_TICK", "15"))


def enqueue_due_reminders(conn) -> int:
    due = conn.execute(
        """
        SELECT id, user_id, text FROM reminders
        WHERE status = 'scheduled' AND remind_at <= now()
        ORDER BY remind_at LIMIT 200 FOR UPDATE SKIP LOCKED
        """
    ).fetchall()
    for r in due:
        job = queue.enqueue(
            conn, "reminder.deliver", {"reminder_id": r["id"]}, user_id=r["user_id"],
            title=f"Recordatorio: {r['text'][:80]}", idempotency_key=f"reminder:{r['id']}",
        )
        conn.execute("UPDATE reminders SET status = 'queued', job_id = %s WHERE id = %s", (job["id"], r["id"]))
    return len(due)


def enqueue_due_schedules(conn, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    due = conn.execute(
        "SELECT * FROM schedules WHERE enabled AND next_run_at <= %s ORDER BY next_run_at LIMIT 100 FOR UPDATE SKIP LOCKED",
        (now,),
    ).fetchall()
    for s in due:
        fire_at = s["next_run_at"]
        queue.enqueue(
            conn, s["job_type"], s["payload"], user_id=s["user_id"], title=s["name"],
            idempotency_key=f"schedule:{s['id']}:{fire_at.isoformat()}",
        )
        nxt = Cron.parse(s["cron"]).next_after(max(now, fire_at), s["timezone"])
        conn.execute("UPDATE schedules SET last_run_at = %s, next_run_at = %s WHERE id = %s", (fire_at, nxt, s["id"]))
    return len(due)


def tick(database_url: str) -> dict:
    with db.connect(database_url) as conn:
        recovered = queue.recover_expired(conn)
        conn.commit()
        reminders = enqueue_due_reminders(conn)
        conn.commit()
        schedules = enqueue_due_schedules(conn)
        conn.commit()
    return {"recovered": recovered, "reminders": reminders, "schedules": schedules}


def loop(database_url: str, stop: threading.Event, tick_s: float = TICK_S) -> None:
    log.info("scheduler started (tick %ss)", tick_s)
    while not stop.is_set():
        try:
            stats = tick(database_url)
            if any(stats.values()):
                log.info("tick %s", stats)
        except Exception:  # noqa: BLE001
            log.exception("scheduler tick failed")
        stop.wait(tick_s)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    cfg = Config.from_env()
    db.migrate(cfg.database_url)
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    loop(cfg.database_url, stop)


if __name__ == "__main__":
    main()
