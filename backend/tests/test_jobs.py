import threading
from datetime import datetime, timedelta, timezone

import pytest

from jarvis import db, scheduler, worker
from jarvis.jobs import queue
from jarvis.jobs.cron import Cron, CronError
from jarvis.jobs.handlers import HANDLERS, PermanentError, handler

UTC = timezone.utc


@pytest.fixture
def temp_handlers():
    added = []

    def register(name, fn):
        handler(name)(fn)
        added.append(name)

    yield register
    for n in added:
        HANDLERS.pop(n, None)


def get_job(conn, job_id):
    return conn.execute("SELECT * FROM jobs WHERE id = %s", (job_id,)).fetchone()


def test_enqueue_is_idempotent(conn):
    a = queue.enqueue(conn, "x", {"n": 1}, idempotency_key="k1")
    b = queue.enqueue(conn, "x", {"n": 2}, idempotency_key="k1")
    assert a["id"] == b["id"]
    assert conn.execute("SELECT count(*) AS n FROM jobs").fetchone()["n"] == 1


def test_concurrent_workers_never_claim_same_job(cfg, conn):
    for i in range(40):
        queue.enqueue(conn, "x", {"i": i})
    claimed, lock = [], threading.Lock()

    def grab(wid):
        with db.connect(cfg.database_url) as c:
            c.autocommit = True
            while (j := queue.claim(c, wid)) is not None:
                with lock:
                    claimed.append(j["id"])

    threads = [threading.Thread(target=grab, args=(f"w{i}",)) for i in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(claimed) == 40 and len(set(claimed)) == 40


def test_worker_runs_job_and_records_result(cfg, conn, temp_handlers):
    def ok(ctx):
        ctx.progress(0.5, "half way")
        return {"answer": ctx.payload["x"] * 2}

    temp_handlers("test.ok", ok)
    j = queue.enqueue(conn, "test.ok", {"x": 21})
    assert worker.run_one(cfg.database_url, "w1")
    row = get_job(conn, j["id"])
    assert row["status"] == "succeeded" and row["result"] == {"answer": 42} and row["progress"] == 1
    assert row["finished_at"] is not None and row["started_at"] is not None
    msgs = [e["message"] for e in conn.execute("SELECT message FROM job_events WHERE job_id=%s ORDER BY id", (j["id"],))]
    assert msgs[0] == "queued" and "half way" in msgs and msgs[-1] == "succeeded"
    assert not worker.run_one(cfg.database_url, "w1")  # queue empty


def test_transient_failure_retries_with_backoff_then_dead(cfg, conn, temp_handlers):
    def boom(ctx):
        raise RuntimeError("network down")

    temp_handlers("test.boom", boom)
    j = queue.enqueue(conn, "test.boom", max_attempts=2)
    worker.run_one(cfg.database_url, "w1")
    row = get_job(conn, j["id"])
    assert row["status"] == "queued" and row["attempts"] == 1 and "network down" in row["last_error"]
    assert row["run_at"] > datetime.now(UTC) + timedelta(seconds=5)  # backoff applied
    assert not worker.run_one(cfg.database_url, "w1")  # not ready yet
    conn.execute("UPDATE jobs SET run_at = now() WHERE id = %s", (j["id"],))
    worker.run_one(cfg.database_url, "w1")
    assert get_job(conn, j["id"])["status"] == "dead"


def test_permanent_error_goes_dead_immediately(cfg, conn, temp_handlers):
    def bad(ctx):
        raise PermanentError("bad payload")

    temp_handlers("test.bad", bad)
    j = queue.enqueue(conn, "test.bad")
    worker.run_one(cfg.database_url, "w1")
    row = get_job(conn, j["id"])
    assert row["status"] == "dead" and row["attempts"] == 1


def test_backoff_is_exponential_and_capped():
    assert [queue.backoff_seconds(n) for n in (1, 2, 3)] == [10, 20, 40]
    assert queue.backoff_seconds(30) == queue.BACKOFF_MAX_S


def test_crashed_worker_job_is_recovered(cfg, conn):
    j = queue.enqueue(conn, "x", max_attempts=3)
    queue.claim(conn, "dead-worker")
    conn.execute("UPDATE jobs SET lease_until = now() - interval '1 second' WHERE id = %s", (j["id"],))
    assert scheduler.tick(cfg.database_url)["recovered"] == 1
    row = get_job(conn, j["id"])
    assert row["status"] == "queued" and row["locked_by"] is None
    # the late worker can no longer complete it
    queue.complete(conn, j["id"], "dead-worker", {})
    assert get_job(conn, j["id"])["status"] == "queued"


def test_running_job_can_be_cancelled_cooperatively(cfg, conn, owner, temp_handlers):
    started, release = threading.Event(), threading.Event()

    def slow(ctx):
        started.set()
        release.wait(5)
        ctx.progress(0.5, "checking in")  # raises Cancelled
        return {"should": "not reach"}

    temp_handlers("test.slow", slow)
    j = queue.enqueue(conn, "test.slow", user_id=owner.user_id)
    t = threading.Thread(target=worker.run_one, args=(cfg.database_url, "w1"))
    t.start()
    assert started.wait(5)
    r = owner.post(f"/api/v1/jobs/{j['id']}/cancel", headers=owner.h)
    assert r.json()["status"] == "cancelling"
    release.set()
    t.join(5)
    assert get_job(conn, j["id"])["status"] == "cancelled"


def test_jobs_api_scoping_cancel_and_retry(owner, intruder, conn):
    queued = queue.enqueue(conn, "x", user_id=owner.user_id, title="mine")
    assert [j["title"] for j in owner.get("/api/v1/jobs?status=active").json()] == ["mine"]
    assert intruder.get("/api/v1/jobs").json() == []
    assert intruder.get(f"/api/v1/jobs/{queued['id']}").status_code == 404
    assert intruder.post(f"/api/v1/jobs/{queued['id']}/cancel", headers=intruder.h).status_code == 404
    assert owner.post(f"/api/v1/jobs/{queued['id']}/cancel", headers=owner.h).json()["status"] == "cancelled"
    detail = owner.get(f"/api/v1/jobs/{queued['id']}").json()
    assert detail["status"] == "cancelled" and [e["message"] for e in detail["events"]][-1] == "cancelled"
    assert owner.post(f"/api/v1/jobs/{queued['id']}/retry", headers=owner.h).status_code == 200
    assert get_job(conn, queued["id"])["status"] == "queued"


def test_reminder_end_to_end_scheduler_worker_notification(cfg, conn, owner):
    past = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
    future = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    due = owner.post("/api/v1/reminders", json={"text": "Comprar regalo", "remind_at": past}, headers=owner.h).json()
    owner.post("/api/v1/reminders", json={"text": "Mañana", "remind_at": future}, headers=owner.h)

    assert scheduler.tick(cfg.database_url)["reminders"] == 1
    assert scheduler.tick(cfg.database_url)["reminders"] == 0  # no double enqueue
    assert worker.run_one(cfg.database_url, "w1")

    rem = conn.execute("SELECT * FROM reminders WHERE id = %s", (due["id"],)).fetchone()
    assert rem["status"] == "delivered" and rem["delivered_at"] is not None
    notes = owner.get("/api/v1/notifications").json()
    assert [n["title"] for n in notes] == ["Comprar regalo"]
    assert owner.get("/api/v1/dashboard").json()["unread_notifications"] == 1
    owner.post("/api/v1/notifications/read-all", headers=owner.h)
    assert owner.get("/api/v1/dashboard").json()["unread_notifications"] == 0


def test_cancelled_reminder_is_not_delivered(cfg, conn, owner):
    past = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
    rid = owner.post("/api/v1/reminders", json={"text": "x", "remind_at": past}, headers=owner.h).json()["id"]
    scheduler.tick(cfg.database_url)
    owner.delete(f"/api/v1/reminders/{rid}", headers=owner.h)
    worker.run_one(cfg.database_url, "w1")
    assert owner.get("/api/v1/notifications").json() == []


def test_schedules_fire_once_and_advance(cfg, conn, owner):
    now = datetime.now(UTC)
    conn.execute(
        "INSERT INTO schedules (user_id, name, cron, timezone, job_type, next_run_at) "
        "VALUES (%s, 'weekly research', '0 9 * * 1', 'Europe/Madrid', 'x', %s)",
        (owner.user_id, now - timedelta(minutes=1)),
    )
    assert scheduler.tick(cfg.database_url)["schedules"] == 1
    assert scheduler.tick(cfg.database_url)["schedules"] == 0
    s = conn.execute("SELECT * FROM schedules").fetchone()
    assert s["next_run_at"] > now
    nxt_local = s["next_run_at"].astimezone(__import__("zoneinfo").ZoneInfo("Europe/Madrid"))
    assert (nxt_local.isoweekday(), nxt_local.hour, nxt_local.minute) == (1, 9, 0)
    assert conn.execute("SELECT count(*) AS n FROM jobs WHERE type='x'").fetchone()["n"] == 1


# ---------- cron ----------

def test_cron_basic_and_timezone():
    c = Cron.parse("0 9 * * 1")  # Mondays 09:00
    after = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)  # Wednesday
    nxt = c.next_after(after, "Europe/Madrid")
    assert nxt == datetime(2026, 12, 7, 8, 0, tzinfo=UTC)  # 09:00 CET = 08:00 UTC


def test_cron_steps_lists_ranges():
    c = Cron.parse("*/15 9-17 * * 1-5")
    nxt = c.next_after(datetime(2026, 12, 4, 17, 50, tzinfo=UTC), "UTC")  # Friday 17:50
    assert nxt == datetime(2026, 12, 7, 9, 0, tzinfo=UTC)
    assert Cron.parse("30 8 1,15 * *").next_after(datetime(2026, 12, 2, tzinfo=UTC), "UTC") == \
        datetime(2026, 12, 15, 8, 30, tzinfo=UTC)


def test_cron_dst_gap_is_skipped():
    # 2027-03-28 02:30 does not exist in Madrid (clocks jump 02:00 -> 03:00).
    nxt = Cron.parse("30 2 * * *").next_after(datetime(2027, 3, 27, 12, 0, tzinfo=UTC), "Europe/Madrid")
    assert nxt == datetime(2027, 3, 29, 0, 30, tzinfo=UTC)  # 02:30 CEST on the 29th


def test_cron_sunday_as_7_and_dom_or_dow():
    assert Cron.parse("0 0 * * 7").next_after(datetime(2026, 12, 2, tzinfo=UTC), "UTC").isoweekday() == 7
    c = Cron.parse("0 0 13 * 5")  # 13th OR any Friday
    assert c.next_after(datetime(2026, 12, 2, tzinfo=UTC), "UTC") == datetime(2026, 12, 4, tzinfo=UTC)


@pytest.mark.parametrize("bad", ["", "* * * *", "60 * * * *", "* 24 * * *", "*/0 * * * *", "a * * * *", "5-1 * * * *"])
def test_cron_rejects_invalid(bad):
    with pytest.raises(CronError):
        Cron.parse(bad)


def test_embedded_workers_deliver_reminders_inside_api_process(cfg, conn):
    """Demo mode (free hosting): scheduler + worker threads run inside the API and stop cleanly."""
    import time
    from dataclasses import replace
    from fastapi.testclient import TestClient
    from jarvis.api.app import create_app
    from conftest import PASSWORD

    app = create_app(replace(cfg, embedded_workers=True), run_migrations=False)
    with TestClient(app) as c:  # runs lifespan startup/shutdown
        assert c.get("/api/v1/auth/status").json()["mode"] == "demo"
        c.post("/api/v1/auth/setup", json={"email": "d@example.com", "display_name": "D", "password": PASSWORD})
        h = {"x-csrf-token": c.cookies.get("jarvis_csrf")}
        past = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
        c.post("/api/v1/reminders", json={"text": "demo", "remind_at": past}, headers=h)
        for _ in range(100):
            if c.get("/api/v1/notifications").json():
                break
            time.sleep(0.2)
        assert [n["title"] for n in c.get("/api/v1/notifications").json()] == ["demo"]
    threads = [t.name for t in threading.enumerate()]
    assert "jarvis-worker" not in threads and "jarvis-scheduler" not in threads
