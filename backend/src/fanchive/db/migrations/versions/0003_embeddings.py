"""embeddings: one pgvector vector per document and model (DESIGN 10.1 3-2, ADR 0002).

Revision ID: 0003
Revises: 0002
Created: 2026-12-11

Needs the pgvector image: CREATE EXTENSION fails on plain postgres:16.
The vector column has no fixed dimension, so models of different sizes share it.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.types import UserDefinedType

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


class _Vector(UserDefinedType[list[float]]):
    """DDL only. Defined here, not imported from tables.py: a migration records the
    schema as it was on this date and must not change when the code does."""

    cache_ok = True

    def get_col_spec(self, **kw: object) -> str:
        return "VECTOR"


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "embeddings",
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("input_sha256", sa.Text(), nullable=False),
        sa.Column("embedding", _Vector(), nullable=False),
        sa.Column("embedded_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("document_id", "model", name=op.f("pk_embeddings")),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_embeddings_document_id_documents"),
            ondelete="CASCADE",
        ),
    )


def downgrade() -> None:
    op.drop_table("embeddings")
    op.execute("DROP EXTENSION IF EXISTS vector")
