from datetime import datetime, timedelta, timezone


def iso(dt):
    return dt.isoformat()


def test_task_crud(owner):
    r = owner.post("/api/v1/tasks", json={"title": "Revisar presupuesto", "priority": 3, "category": "trabajo",
                                          "due_at": "2026-12-03T10:00:00+01:00"}, headers=owner.h)
    assert r.status_code == 201
    t = r.json()
    assert t["status"] == "open" and t["priority"] == 3
    assert [x["id"] for x in owner.get("/api/v1/tasks").json()] == [t["id"]]

    r = owner.patch(f"/api/v1/tasks/{t['id']}", json={"status": "done"}, headers=owner.h)
    assert r.json()["status"] == "done" and r.json()["completed_at"] is not None
    assert owner.get("/api/v1/tasks").json() == []
    assert len(owner.get("/api/v1/tasks?status=done").json()) == 1

    r = owner.patch(f"/api/v1/tasks/{t['id']}", json={"clear_due": True, "status": "open"}, headers=owner.h)
    assert r.json()["due_at"] is None and r.json()["completed_at"] is None

    assert owner.delete(f"/api/v1/tasks/{t['id']}", headers=owner.h).status_code == 200
    assert owner.get("/api/v1/tasks?status=all").json() == []


def test_naive_datetime_rejected(owner):
    r = owner.post("/api/v1/tasks", json={"title": "x", "due_at": "2026-12-03T10:00:00"}, headers=owner.h)
    assert r.status_code == 422


def test_user_data_isolation(owner, intruder):
    t = owner.post("/api/v1/tasks", json={"title": "private"}, headers=owner.h).json()
    rem = owner.post("/api/v1/reminders", json={"text": "secret", "remind_at": iso(
        datetime.now(timezone.utc) + timedelta(days=1))}, headers=owner.h).json()
    assert intruder.get("/api/v1/tasks?status=all").json() == []
    assert intruder.get("/api/v1/reminders").json() == []
    assert intruder.patch(f"/api/v1/tasks/{t['id']}", json={"title": "hacked"}, headers=intruder.h).status_code == 404
    assert intruder.delete(f"/api/v1/tasks/{t['id']}", headers=intruder.h).status_code == 404
    assert intruder.delete(f"/api/v1/reminders/{rem['id']}", headers=intruder.h).status_code == 404
    r = intruder.post("/api/v1/reminders", json={"text": "x", "task_id": t["id"], "remind_at": iso(
        datetime.now(timezone.utc))}, headers=intruder.h)
    assert r.status_code == 404
    assert owner.get("/api/v1/tasks").json()[0]["title"] == "private"


def test_reminder_create_list_cancel(owner):
    at = datetime.now(timezone.utc) + timedelta(hours=2)
    r = owner.post("/api/v1/reminders", json={"text": "Llamar a Manu", "remind_at": iso(at)}, headers=owner.h)
    assert r.status_code == 201 and r.json()["status"] == "scheduled"
    rid = r.json()["id"]
    assert len(owner.get("/api/v1/reminders").json()) == 1
    assert owner.delete(f"/api/v1/reminders/{rid}", headers=owner.h).status_code == 200
    assert owner.get("/api/v1/reminders").json() == []
    assert owner.delete(f"/api/v1/reminders/{rid}", headers=owner.h).status_code == 404


def test_settings_roundtrip_and_validation(owner):
    s = owner.get("/api/v1/settings").json()
    assert s["timezone"] == "Europe/Madrid" and s["theme_motion"] == "full"
    r = owner.put("/api/v1/settings", json={"display_name": "Mauro S", "timezone": "America/New_York",
                                            "theme_motion": "reduced"}, headers=owner.h)
    assert r.status_code == 200
    s = owner.get("/api/v1/settings").json()
    assert (s["display_name"], s["timezone"], s["theme_motion"]) == ("Mauro S", "America/New_York", "reduced")
    assert owner.get("/api/v1/dashboard").json()["preferences"]["theme_motion"] == "reduced"
    assert owner.put("/api/v1/settings", json={"timezone": "Mars/Base"}, headers=owner.h).status_code == 422
    assert owner.put("/api/v1/settings", json={"evil": "x"}, headers=owner.h).status_code == 200
    assert "evil" not in owner.get("/api/v1/settings").json()


def test_dashboard_reports_honest_integration_state(owner):
    owner.post("/api/v1/tasks", json={"title": "hoy", "due_at": iso(datetime.now(timezone.utc))}, headers=owner.h)
    owner.post("/api/v1/tasks", json={"title": "sin fecha"}, headers=owner.h)
    d = owner.get("/api/v1/dashboard").json()
    assert [t["title"] for t in d["tasks_due"]] == ["hoy"]
    assert d["open_task_count"] == 2
    assert d["integrations"]["google_calendar"] == "not_connected"


def test_activity_log_records_actions(owner):
    owner.post("/api/v1/tasks", json={"title": "a"}, headers=owner.h)
    actions = [a["action"] for a in owner.get("/api/v1/activity").json()]
    assert "task.created" in actions and "account.created" in actions


def test_spa_fallback_when_not_built(app):
    from conftest import make_client
    assert make_client(app).get("/").status_code == 503
    assert make_client(app).get("/api/v1/nope").status_code == 404
