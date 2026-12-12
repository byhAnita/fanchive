"""Tests against a real Postgres (DESIGN 4.3). Skipped unless TEST_DATABASE_URL is set
(failed instead, when REQUIRE_TEST_DATABASE=1, as in CI).

The session starts by dropping the schema and rebuilding it through the
migrations, so the URL must name a database whose name ends in `_test`.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, make_url, text

from fanchive.db.engine import make_engine

BACKEND = Path(__file__).resolve().parents[2]


def checked_test_url(url: str | None) -> str:
    if not url:
        if os.environ.get("REQUIRE_TEST_DATABASE") == "1":  # set in CI: a skip there hides a fault
            pytest.fail("TEST_DATABASE_URL is not set, and REQUIRE_TEST_DATABASE=1")
        pytest.skip("TEST_DATABASE_URL is not set")
    name = make_url(url).database or ""
    if not name.endswith("_test"):
        pytest.fail(f"refusing database {name!r}: the tests drop its schema; use a *_test one")
    return url


def alembic_config(url: str) -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    cfg.attributes["database_url"] = url
    return cfg


@pytest.fixture
def url_guard() -> Callable[[str | None], str]:
    return checked_test_url


@pytest.fixture(scope="session")
def test_url() -> str:
    return checked_test_url(os.environ.get("TEST_DATABASE_URL"))


@pytest.fixture(scope="session")
def engine(test_url: str) -> Iterator[Engine]:
    eng = make_engine(test_url)
    with eng.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    command.upgrade(alembic_config(test_url), "head")
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine: Engine) -> Engine:
    """The migrated test database, with every table empty."""
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE embeddings, documents, crawl_runs, aliases, sources"))
    return engine


@pytest.fixture
def alembic_cfg(test_url: str) -> Config:
    return alembic_config(test_url)
