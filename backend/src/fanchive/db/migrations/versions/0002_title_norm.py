"""documents.title_norm: the folded title, for search (DESIGN 4.1, 4.3, 7.5).

Revision ID: 0002
Revises: 0001
Created: 2026-12-07

Three steps: add the column, fill it for rows already stored, then add the CHECK.
The fill calls today's normalize(), unlike 0001, which freezes its value lists:
title_norm is derived (DESIGN 6), and every `fanchive load` writes it again from
the current code, so a later normalize() is picked up by the next load anyway.
On a fresh database there is nothing to fill; offline (`--sql`) prints no fill.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# A CHECK passes when its expression is NULL, so the length test alone would
# accept a title without a title_norm: the first half refuses that.
TITLE_NORM_CHECK = (
    "(title IS NULL) = (title_norm IS NULL)"
    " AND (title IS NULL OR char_length(title_norm) = char_length(title))"
)


def upgrade() -> None:
    op.add_column("documents", sa.Column("title_norm", sa.Text(), nullable=True))
    if not context.is_offline_mode():
        _fill_title_norm()
    op.create_check_constraint(
        op.f("ck_documents_title_norm_same_length"), "documents", TITLE_NORM_CHECK
    )


def _fill_title_norm() -> None:
    from fanchive.normalize.text import normalize

    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, title FROM documents WHERE title IS NOT NULL"))
    updates = [{"id": row.id, "norm": normalize(row.title)} for row in rows]
    if updates:
        conn.execute(sa.text("UPDATE documents SET title_norm = :norm WHERE id = :id"), updates)


def downgrade() -> None:
    op.drop_constraint(op.f("ck_documents_title_norm_same_length"), "documents", type_="check")
    op.drop_column("documents", "title_norm")
