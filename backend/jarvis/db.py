"""Database access (psycopg 3, plain SQL) and migrations."""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def connect(database_url: str) -> psycopg.Connection:
    return psycopg.connect(database_url, row_factory=dict_row)


@contextlib.contextmanager
def transaction(database_url: str) -> Iterator[psycopg.Connection]:
    """Open a connection, commit on success, roll back on error."""
    with connect(database_url) as conn:  # psycopg commits/rolls back on exit
        yield conn


def migrate(database_url: str) -> list[str]:
    """Apply pending SQL migrations in filename order. Returns the names applied."""
    applied: list[str] = []
    with connect(database_url) as conn:
        conn.execute("SELECT pg_advisory_lock(727274)")  # serialise concurrent starters
        try:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations "
                "(name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
            )
            conn.commit()
            done = {r["name"] for r in conn.execute("SELECT name FROM schema_migrations")}
            for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
                if path.name in done:
                    continue
                with conn.transaction():
                    conn.execute(path.read_text())
                    conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))
                applied.append(path.name)
        finally:
            conn.execute("SELECT pg_advisory_unlock(727274)")
            conn.commit()
    return applied
