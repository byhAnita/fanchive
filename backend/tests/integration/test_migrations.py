"""The migrations on a real Postgres: they build what tables.py describes, and undo it."""

from __future__ import annotations

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from fanchive.db.tables import Base


def differences(engine):
    with engine.connect() as conn:
        return compare_metadata(MigrationContext.configure(conn), Base.metadata)


def test_migrated_database_matches_tables_py(engine):
    # Columns, types, nullability, keys and indexes as Postgres reports them.
    # CHECK constraints are not compared here: tests/unit/test_schema.py covers them.
    assert differences(engine) == []


def test_downgrade_removes_every_table_and_upgrade_restores_them(engine, alembic_cfg):
    command.downgrade(alembic_cfg, "base")
    assert inspect(engine).get_table_names() == ["alembic_version"]
    command.upgrade(alembic_cfg, "head")
    assert differences(engine) == []


def test_the_database_refuses_a_search_text_of_another_length(db):
    # DESIGN 6: offsets in text_norm are offsets in text. Postgres enforces it.
    insert_source = text(
        "INSERT INTO sources VALUES ('s:1', 'p', 'k', 'sina_blog', 'sina_blog', 'idol', '{}')"
    )
    insert_document = text(
        "INSERT INTO documents (platform, source_key, external_id, url, role, is_featured,"
        " engagement, text, text_norm, lang, published_at, date_precision, entities, media,"
        " raw_path, content_hash, fetched_at, parser_version) VALUES ('sina_blog', 's:1', '1',"
        " 'u', 'idol', false, '{}', 'ab', :norm, 'zh', now(), 'exact', '{}', '[]', 'r', 'h',"
        " now(), 'v')"
    )
    with db.begin() as conn:
        conn.execute(insert_source)
        conn.execute(insert_document, {"norm": "ab"})  # same length: accepted
    with pytest.raises(IntegrityError, match="ck_documents_text_norm_same_length"):
        with db.begin() as conn:
            conn.execute(insert_document.bindparams(norm="abc"))


INSERT_SOURCE = text(
    "INSERT INTO sources VALUES ('s:1', 'p', 'k', 'sina_blog', 'sina_blog', 'idol', '{}')"
)


def insert_titled(conn, external_id: str, title: str | None, title_norm: str | None = None):
    """A document with text 'ab'; title_norm is left out when the column may not exist."""
    columns = ", title_norm" if title_norm is not None else ""
    values = ", :title_norm" if title_norm is not None else ""
    conn.execute(
        text(
            "INSERT INTO documents (platform, source_key, external_id, url, role, is_featured,"
            " engagement, title, text, text_norm, lang, published_at, date_precision, entities,"
            f" media, raw_path, content_hash, fetched_at, parser_version{columns}) VALUES"
            " ('sina_blog', 's:1', :id, 'u', 'idol', false, '{}', :title, 'ab', 'ab', 'zh',"
            f" now(), 'exact', '{{}}', '[]', 'r', 'h', now(), 'v'{values})"
        ),
        {"id": external_id, "title": title, "title_norm": title_norm},
    )


def test_0002_fills_title_norm_for_rows_stored_before_it(engine, alembic_cfg):
    command.downgrade(alembic_cfg, "0001")
    try:
        with engine.begin() as conn:
            conn.execute(text("TRUNCATE documents, crawl_runs, aliases, sources"))
            conn.execute(INSERT_SOURCE)
            insert_titled(conn, "titled", "\u53b2\u5a1c ABC")  # traditional, upper case
            insert_titled(conn, "untitled", None)
        command.upgrade(alembic_cfg, "head")
        with engine.connect() as conn:
            rows = dict(conn.execute(text("SELECT external_id, title_norm FROM documents")).all())
    finally:
        command.upgrade(alembic_cfg, "head")
    assert rows == {"titled": "\u5389\u5a1c abc", "untitled": None}


@pytest.mark.parametrize(
    "title, title_norm, ok",
    [
        ("Ab", "ab", True),
        (None, None, True),
        ("Ab", None, False),  # a CHECK whose expression is NULL passes: the first half refuses it
        (None, "ab", False),
        ("Ab", "abc", False),
    ],
    ids=["same-length", "no-title", "title-without-norm", "norm-without-title", "other-length"],
)
def test_the_database_keeps_title_norm_with_its_title(db, title, title_norm, ok):
    with db.begin() as conn:
        conn.execute(INSERT_SOURCE)

    def insert():
        with db.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO documents (platform, source_key, external_id, url, role,"
                    " is_featured, engagement, title, title_norm, text, text_norm, lang,"
                    " published_at, date_precision, entities, media, raw_path, content_hash,"
                    " fetched_at, parser_version) VALUES ('sina_blog', 's:1', '1', 'u', 'idol',"
                    " false, '{}', :title, :norm, 'ab', 'ab', 'zh', now(), 'exact', '{}', '[]',"
                    " 'r', 'h', now(), 'v')"
                ),
                {"title": title, "norm": title_norm},
            )

    if ok:
        insert()
    else:
        with pytest.raises(IntegrityError, match="ck_documents_title_norm_same_length"):
            insert()


@pytest.mark.parametrize(
    "url, ok",
    [
        ("postgresql+psycopg://u:p@127.0.0.1:5432/fanchive_test", True),
        ("postgresql+psycopg://u:p@127.0.0.1:5432/fanchive", False),
        ("postgresql+psycopg://u:p@127.0.0.1:5432/test_fanchive", False),
    ],
)
def test_only_a_database_named_test_is_used(url_guard, url, ok):
    if ok:
        assert url_guard(url) == url
    else:
        with pytest.raises(pytest.fail.Exception, match="refusing"):
            url_guard(url)


@pytest.mark.parametrize(
    "required, outcome", [("1", pytest.fail.Exception), (None, pytest.skip.Exception)]
)
def test_a_missing_url_skips_unless_required(url_guard, monkeypatch, required, outcome):
    if required is None:
        monkeypatch.delenv("REQUIRE_TEST_DATABASE", raising=False)
    else:
        monkeypatch.setenv("REQUIRE_TEST_DATABASE", required)
    # Catch both: a skip escaping a raises(fail) would be reported as a skip, not a failure.
    with pytest.raises((pytest.fail.Exception, pytest.skip.Exception)) as caught:
        url_guard(None)
    assert caught.type is outcome
