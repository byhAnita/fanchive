"""The migrations create exactly the tables in db/tables.py (DESIGN 4.3).

No database: Alembic renders the migrations as SQL (offline mode), SQLAlchemy
renders the tables as SQL, and the two must hold the same statements. Lines inside
a CREATE TABLE are compared as a set, so only the order of constraints may differ.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

from fanchive.db.tables import DATE_PRECISIONS, ROLES, Base, one_of

BACKEND = Path(__file__).resolve().parents[2]

Statement = tuple[str, frozenset[str]]


def _statements(sql: str) -> set[Statement]:
    """Each statement as (first line, set of the other lines), commas and spaces stripped."""
    out: set[Statement] = set()
    for chunk in sql.split(";"):
        lines = [
            line.strip().rstrip(",").strip()
            for line in chunk.splitlines()
            if line.strip() and not line.strip().startswith("--")
        ]
        if not lines or lines[0] in ("BEGIN", "COMMIT") or "alembic_version" in lines[0]:
            continue
        out.add((lines[0], frozenset(lines[1:])))
    return out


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


def test_migration_chain_is_linear_from_0001() -> None:
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(_alembic_config(io.StringIO()))
    assert script.get_heads() == [script.get_current_head()]
    assert [rev.revision for rev in script.walk_revisions()][-1] == "0001"
