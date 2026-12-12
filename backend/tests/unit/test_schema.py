"""The migrations create exactly the tables in db/tables.py (DESIGN 4.3).

No database: Alembic renders the migrations as SQL (offline mode), SQLAlchemy
renders the tables as SQL, and the two must hold the same statements. Lines inside
a CREATE TABLE are compared as a set, so only the order of constraints may differ.
A later migration's ALTER TABLE ... ADD is replayed into its table's CREATE
statement first; any other ALTER fails the test until the replay learns it.
CREATE EXTENSION has no counterpart in tables.py; it is set aside and checked alone.
"""

from __future__ import annotations

import io
import re
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

from fanchive.db.tables import DATE_PRECISIONS, ROLES, Base, one_of

BACKEND = Path(__file__).resolve().parents[2]

Statement = tuple[str, frozenset[str]]


ADD_RE = re.compile(r"ALTER TABLE (\w+) ADD (?:COLUMN )?(.+)")


def _statements(sql: str) -> set[Statement]:
    """Each statement as (first line, set of the other lines), commas and spaces stripped.
    `ALTER TABLE t ADD [COLUMN] x` becomes the line x of `CREATE TABLE t (`."""
    tables: dict[str, set[str]] = {}
    others: set[Statement] = set()
    for chunk in sql.split(";"):
        lines = [
            line.strip().rstrip(",").strip()
            for line in chunk.splitlines()
            if line.strip() and not line.strip().startswith("--")
        ]
        if not lines or lines[0] in ("BEGIN", "COMMIT") or "alembic_version" in lines[0]:
            continue
        if lines[0].startswith("CREATE EXTENSION "):
            continue  # tables.py cannot say it; test_the_vector_extension_is_created
        if lines[0].startswith("CREATE TABLE "):
            tables[lines[0]] = set(lines[1:])
        elif m := ADD_RE.fullmatch(" ".join(lines)):
            tables[f"CREATE TABLE {m[1]} ("].add(m[2])  # KeyError: a table no CREATE made
        elif lines[0].startswith(("ALTER ", "DROP ")):
            raise AssertionError(f"the replay cannot apply: {lines[0]}")
        else:
            others.add((lines[0], frozenset(lines[1:])))
    return others | {(head, frozenset(body)) for head, body in tables.items()}


def _alembic_config(buffer: io.StringIO) -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"), output_buffer=buffer)
    cfg.attributes["configure_logger"] = False
    return cfg


def _migration_sql() -> str:
    buffer = io.StringIO()
    command.upgrade(_alembic_config(buffer), "head", sql=True)
    return buffer.getvalue()


def _tables_sql() -> str:
    dialect = postgresql.dialect()
    parts = []
    for table in Base.metadata.sorted_tables:
        parts.append(str(CreateTable(table).compile(dialect=dialect)))
        parts.extend(str(CreateIndex(index).compile(dialect=dialect)) for index in table.indexes)
    return ";\n".join(parts) + ";"


def test_migrations_create_exactly_the_tables_in_tables_py() -> None:
    from_migrations = _statements(_migration_sql())
    from_tables = _statements(_tables_sql())
    assert from_migrations == from_tables, (
        f"only in migrations: {from_migrations - from_tables}\n"
        f"only in tables.py: {from_tables - from_migrations}"
    )


def test_the_comparison_sees_inside_a_table() -> None:
    """Guard for the test above: a statement set that drops one line differs."""
    sql = _tables_sql()
    assert _statements(sql) != _statements(sql.replace("NOT NULL", "", 1))


def test_an_added_column_is_replayed_into_its_table() -> None:
    created = """CREATE TABLE t (
        a TEXT,
        b TEXT
    );"""
    altered = """CREATE TABLE t (
        a TEXT
    );
    ALTER TABLE t ADD COLUMN b TEXT;"""
    assert _statements(altered) == _statements(created)
    with pytest.raises(AssertionError, match="cannot apply"):
        _statements(altered + " ALTER TABLE t DROP COLUMN b;")


@pytest.mark.parametrize(
    ("column", "values", "expected_in_sql"),
    [
        ("role", ROLES, "'idol', 'official', 'fanclub', 'media', 'fan', 'unknown'"),
        ("date_precision", DATE_PRECISIONS, "'exact', 'day', 'month', 'year', 'unknown'"),
    ],
)
def test_check_lists_match_the_pydantic_literals(
    column: str, values: tuple[str, ...], expected_in_sql: str
) -> None:
    # The migration freezes the lists as text; tables.py derives them from models.py.
    # The drift test above then fails when models.py gains a value without a migration.
    assert one_of(column, values) == f"{column} IN ({expected_in_sql})"


def test_the_vector_extension_is_created_before_the_embeddings_table() -> None:
    sql = _migration_sql()
    assert "CREATE EXTENSION IF NOT EXISTS vector;" in sql
    assert sql.index("CREATE EXTENSION IF NOT EXISTS vector") < sql.index("CREATE TABLE embeddings")


def test_migration_chain_is_linear_from_0001() -> None:
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(_alembic_config(io.StringIO()))
    assert script.get_heads() == [script.get_current_head()]
    assert [rev.revision for rev in script.walk_revisions()][-1] == "0001"
