"""Initial schema: sources, crawl_runs, aliases, documents (DESIGN 4.1 to 4.3).

Revision ID: 0001
Revises:
Created: 2026-12-06

Value lists are written out here, not imported from fanchive.models: a migration
records the schema as it was on this date, and must not change when the code does.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLE_CHECK = "role IN ('idol', 'official', 'fanclub', 'media', 'fan', 'unknown')"
DATE_PRECISION_CHECK = "date_precision IN ('exact', 'day', 'month', 'year', 'unknown')"
TIMESTAMPTZ = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "sources",
        sa.Column("source_key", sa.Text(), nullable=False),
        sa.Column("pack", sa.Text(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("platform", sa.Text(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("name", postgresql.JSONB(), nullable=False),
        sa.PrimaryKeyConstraint("source_key", name=op.f("pk_sources")),
        sa.UniqueConstraint("pack", "key", name=op.f("uq_sources_pack_key")),
        sa.CheckConstraint(ROLE_CHECK, name=op.f("ck_sources_role")),
    )

    op.create_table(
        "crawl_runs",
        sa.Column("source_key", sa.Text(), nullable=False),
        sa.Column("run_id", sa.Text(), nullable=False),
        sa.Column("raw_dir", sa.Text(), nullable=False),
        sa.Column("started_at", TIMESTAMPTZ, nullable=False),
        sa.Column("finished_at", TIMESTAMPTZ, nullable=False),
        sa.Column("crawl_counts", postgresql.JSONB(), nullable=False),
        sa.Column("loaded_at", TIMESTAMPTZ, nullable=False),
        sa.Column("load_counts", postgresql.JSONB(), nullable=False),
        sa.PrimaryKeyConstraint("source_key", "run_id", name=op.f("pk_crawl_runs")),
        sa.ForeignKeyConstraint(
            ["source_key"], ["sources.source_key"], name=op.f("fk_crawl_runs_source_key_sources")
        ),
    )

    op.create_table(
        "aliases",
        sa.Column("pack", sa.Text(), nullable=False),
        sa.Column("entity_id", sa.Text(), nullable=False),
        sa.Column("lang", sa.Text(), nullable=False),
        sa.Column("alias", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("pack", "entity_id", "lang", "alias", name=op.f("pk_aliases")),
    )

    op.create_table(
        "documents",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("platform", sa.Text(), nullable=False),
        sa.Column("source_key", sa.Text(), nullable=False),
        sa.Column("external_id", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("archive_url", sa.Text(), nullable=True),
        sa.Column("via", sa.Text(), nullable=True),
        sa.Column("origin_id", sa.Text(), nullable=True),
        sa.Column("author_name", sa.Text(), nullable=True),
        sa.Column("author_hash", sa.Text(), nullable=True),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("is_featured", sa.Boolean(), nullable=False),
        sa.Column("curated_by", sa.Text(), nullable=True),
        sa.Column("engagement", postgresql.JSONB(), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("text_norm", sa.Text(), nullable=False),
        sa.Column("lang", sa.Text(), nullable=False),
        sa.Column("published_at", TIMESTAMPTZ, nullable=False),
        sa.Column("date_precision", sa.Text(), nullable=False),
        sa.Column("entities", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("media", postgresql.JSONB(), nullable=False),
        sa.Column("raw_path", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("fetched_at", TIMESTAMPTZ, nullable=False),
        sa.Column("parser_version", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_documents")),
        sa.UniqueConstraint(
            "source_key", "external_id", name=op.f("uq_documents_source_key_external_id")
        ),
        sa.ForeignKeyConstraint(
            ["source_key"], ["sources.source_key"], name=op.f("fk_documents_source_key_sources")
        ),
        sa.CheckConstraint(ROLE_CHECK, name=op.f("ck_documents_role")),
        sa.CheckConstraint(DATE_PRECISION_CHECK, name=op.f("ck_documents_date_precision")),
        sa.CheckConstraint(
            "char_length(text_norm) = char_length(text)",
            name=op.f("ck_documents_text_norm_same_length"),
        ),
    )
    op.create_index(op.f("ix_documents_published_at"), "documents", ["published_at"])
    op.create_index(op.f("ix_documents_platform"), "documents", ["platform"])
    op.create_index(op.f("ix_documents_role"), "documents", ["role"])


def downgrade() -> None:
    op.drop_table("documents")
    op.drop_table("aliases")
    op.drop_table("crawl_runs")
    op.drop_table("sources")
