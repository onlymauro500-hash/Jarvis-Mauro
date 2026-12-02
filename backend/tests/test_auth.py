from jarvis.config import Config
from jarvis.api.app import create_app
from jarvis.security import SecretBox, hash_password, verify_password

from conftest import PASSWORD, make_client


def test_password_hash_roundtrip():
    h = hash_password("s3cret-password")
    assert h.startswith("scrypt$") and "s3cret" not in h
    assert verify_password("s3cret-password", h)
    assert not verify_password("wrong", h)
    assert not verify_password("x", "garbage")


def test_secret_box_roundtrip_and_context_binding():
    import pytest
    box = SecretBox(SecretBox.generate_key())
    blob = box.encrypt("refresh-token", "google:user1")
    assert "refresh-token" not in blob
    assert box.decrypt(blob, "google:user1") == "refresh-token"
    with pytest.raises(Exception):
        box.decrypt(blob, "google:user2")
    # hosting platforms often generate non-base64 secrets: accepted if long enough, rejected if short
    long_box = SecretBox("x" * 10 + "render-generated-secret-value-123")
    assert long_box.decrypt(long_box.encrypt("v", "c"), "c") == "v"
    with pytest.raises(ValueError):
        SecretBox("short")


def test_setup_then_status_and_me(owner):
    s = owner.get("/api/v1/auth/status").json()
    assert s["setup_required"] is False and s["user"]["display_name"] == "Mauro"
    assert owner.get("/api/v1/auth/me").json()["email"] == "owner@example.com"
    cookie = owner.cookies.jar
    assert any(c.name == "jarvis_session" and c.has_nonstandard_attr("HttpOnly") for c in cookie)


def test_setup_only_once(owner, app):
    r = make_client(app).post("/api/v1/auth/setup", json={
        "email": "x@example.com", "display_name": "X", "password": PASSWORD})
    assert r.status_code == 409


def test_setup_token_enforced(cfg):
    app = create_app(Config(database_url=cfg.database_url, setup_token="tok123", frontend_dist="/x"),
                     run_migrations=False)
    c = make_client(app)
    body = {"email": "a@example.com", "display_name": "A", "password": PASSWORD}
    assert c.post("/api/v1/auth/setup", json={**body, "setup_token": "nope"}).status_code == 403
    assert c.post("/api/v1/auth/setup", json={**body, "setup_token": "tok123"}).status_code == 201


def test_short_password_rejected(app):
    r = make_client(app).post("/api/v1/auth/setup", json={"email": "a@example.com", "display_name": "A",
                                                          "password": "short"})
    assert r.status_code == 422


def test_unauthenticated_is_rejected(app):
    c = make_client(app)
    for path in ("/api/v1/tasks", "/api/v1/dashboard", "/api/v1/jobs", "/api/v1/settings"):
        assert c.get(path).status_code == 401


def test_csrf_required_for_mutations(owner):
    assert owner.post("/api/v1/tasks", json={"title": "x"}).status_code == 403
    assert owner.post("/api/v1/tasks", json={"title": "x"}, headers={"x-csrf-token": "bad"}).status_code == 403
    assert owner.post("/api/v1/tasks", json={"title": "x"}, headers=owner.h).status_code == 201


def test_login_logout_and_bad_password(owner, app):
    c = make_client(app)
    assert c.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "nope"}).status_code == 401
    assert c.post("/api/v1/auth/login", json={"email": "OWNER@example.com", "password": PASSWORD}).status_code == 200
    h = {"x-csrf-token": c.cookies.get("jarvis_csrf")}
    assert c.post("/api/v1/auth/logout", headers=h).status_code == 200
    assert c.get("/api/v1/auth/me").status_code == 401


def test_login_throttled_after_repeated_failures(owner, app):
    c = make_client(app)
    for _ in range(5):
        assert c.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "bad"}).status_code == 401
    r = c.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": PASSWORD})
    assert r.status_code == 429


def test_session_token_not_stored_in_clear(owner, conn):
    token = owner.cookies.get("jarvis_session")
    rows = conn.execute("SELECT token_hash FROM sessions").fetchall()
    assert rows and all(token.encode() not in bytes(r["token_hash"]) for r in rows)


def test_production_config_requires_secrets(monkeypatch):
    import pytest
    monkeypatch.setenv("JARVIS_ENV", "production")
    monkeypatch.delenv("JARVIS_MASTER_KEY", raising=False)
    with pytest.raises(RuntimeError):
        Config.from_env()


def test_security_headers(app):
    r = make_client(app).get("/api/v1/health")
    assert r.status_code == 200
    assert r.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store"
