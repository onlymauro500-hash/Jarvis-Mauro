"""Worker process: claims jobs from the Postgres queue and runs them.

Run several copies for parallelism:  python -m jarvis.worker
Independent of any browser session; survives API restarts. A killed worker's job is
re-queued by the scheduler once its lease expires.
"""

from __future__ import annotations

import logging
import os
import signal
import socket
import threading
import time
import traceback

from jarvis import db
from jarvis.config import Config
from jarvis.jobs import queue
from jarvis.jobs.handlers import HANDLERS, Cancelled, JobContext, PermanentError

log = logging.getLogger("jarvis.worker")


def run_one(database_url: str, worker_id: str) -> bool:
    """Claim and execute at most one job. Returns True if a job was processed."""
    with db.connect(database_url) as conn:
        conn.autocommit = True
        job = queue.claim(conn, worker_id, list(HANDLERS))
        if job is None:
            return False
        fn = HANDLERS[job["type"]]
        try:
            if job["cancel_requested"]:
                raise Cancelled()
            result = fn(JobContext(conn, job, worker_id))
        except Cancelled:
            queue.mark_cancelled(conn, job["id"])
        except PermanentError as exc:
            queue.fail(conn, job["id"], worker_id, str(exc), permanent=True)
        except Exception as exc:  # noqa: BLE001 - any other error is retried
            log.warning("job %s failed: %s", job["id"], exc)
            queue.fail(conn, job["id"], worker_id, f"{type(exc).__name__}: {exc}\n{traceback.format_exc(limit=3)}")
        else:
            queue.complete(conn, job["id"], worker_id, result)
        return True


def loop(database_url: str, worker_id: str, stop: threading.Event) -> None:
    """Process jobs until `stop` is set, backing off while the queue is empty."""
    log.info("worker %s started (job types: %s)", worker_id, ", ".join(HANDLERS))
    idle = 0.5
    while not stop.is_set():
        try:
            if run_one(database_url, worker_id):
                idle = 0.5
                continue
        except Exception:  # noqa: BLE001 - DB down etc.: back off, never crash-loop
            log.exception("worker loop error")
        stop.wait(idle)
        idle = min(idle * 2, 5.0)
    log.info("worker %s stopped", worker_id)


def default_worker_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}:{threading.get_ident()}"


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    cfg = Config.from_env()
    db.migrate(cfg.database_url)
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    loop(cfg.database_url, default_worker_id(), stop)


if __name__ == "__main__":
    main()
