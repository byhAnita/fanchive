"""The one place that makes a database engine (DESIGN 4.3, "Connection")."""

from __future__ import annotations

import os

from sqlalchemy import Engine, create_engine

CONNECT_TIMEOUT_S = 10  # a wrong host fails in seconds instead of hanging


class NoDatabaseUrl(RuntimeError):
    """DATABASE_URL is not set."""


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise NoDatabaseUrl("DATABASE_URL is not set (see .env.example)")
    return url


def make_engine(url: str) -> Engine:
    # pool_pre_ping: a pooled connection is tested before use, so one that Postgres
    # closed (a restart) is replaced instead of failing the next request.
    return create_engine(
        url, connect_args={"connect_timeout": CONNECT_TIMEOUT_S}, pool_pre_ping=True
    )
