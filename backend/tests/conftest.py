import os

import pytest
from fastapi.testclient import TestClient

from jarvis import db
from jarvis.api import routes_auth
from jarvis.api.app import create_app
from jarvis.config import Config
from jarvis.security import hash_password

TEST_DB = os.environ.get("JARVIS_TEST_DATABASE_URL", "postgresql://jarvis:jarvis@127.0.0.1:5432/jarvis_test")
PASSWORD = "correct horse battery"


@pytest.fixture(scope="session")
def cfg():
    with db.connect(TEST_DB) as conn:
        conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    db.migrate(TEST_DB)
    return Config(database_url=TEST_DB, frontend_dist="/nonexistent")


@pytest.fixture(autouse=True)
def clean(cfg):
    with db.connect(cfg.database_url) as conn:
        tables = [r["tablename"] for r in conn.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename <> 'schema_migrations'")]
        conn.execute(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE")
    routes_auth._FAILS.clear()
    yield


@pytest.fixture
def conn(cfg):
    with db.connect(cfg.database_url) as c:
        c.autocommit = True
        yield c


@pytest.fixture
def app(cfg):
    return create_app(cfg, run_migrations=False)


def make_client(app):
    return TestClient(app, base_url="http://testserver")


def login_headers(client) -> dict:
    return {"x-csrf-token": client.cookies.get("jarvis_csrf")}


@pytest.fixture
def owner(app):
    """A logged-in client for the owner account; `.h` holds the CSRF header."""
    c = make_client(app)
    r = c.post("/api/v1/auth/setup", json={"email": "owner@example.com", "display_name": "Mauro",
                                           "password": PASSWORD, "timezone": "Europe/Madrid"})
    assert r.status_code == 201, r.text
    c.h = login_headers(c)
    c.user_id = r.json()["user"]["id"]
    return c


@pytest.fixture
def intruder(app, conn):
    """A second user (inserted directly; only one owner can be created via setup)."""
    conn.execute(
        "INSERT INTO users (email, display_name, password_hash) VALUES ('other@example.com', 'Other', %s)",
        (hash_password(PASSWORD),),
    )
    c = make_client(app)
    assert c.post("/api/v1/auth/login", json={"email": "other@example.com", "password": PASSWORD}).status_code == 200
    c.h = login_headers(c)
    return c
