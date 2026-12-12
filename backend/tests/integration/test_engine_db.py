"""The engine survives a database restart (DESIGN 4.3, "Connection")."""

from __future__ import annotations

from sqlalchemy import text

from fanchive.db.engine import make_engine


def test_a_connection_closed_by_the_database_is_replaced(test_url, engine):
    # A restart of Postgres closes every open connection from its side. The pool
    # must notice before handing one out, or the next search fails (seen on the
    # server: 503 on the first search after the image swap, 2026-12-12).
    eng = make_engine(test_url)
    try:
        with eng.connect() as conn:
            pid = conn.execute(text("SELECT pg_backend_pid()")).scalar_one()
        # The connection is back in the pool now; close it from the database side.
        with engine.connect() as other:
            killed = other.execute(text("SELECT pg_terminate_backend(:pid)"), {"pid": pid})
            assert killed.scalar_one() is True
        with eng.connect() as conn:
            assert conn.execute(text("SELECT 1")).scalar_one() == 1
            assert conn.execute(text("SELECT pg_backend_pid()")).scalar_one() != pid
    finally:
        eng.dispose()
