"""Postgres tables, DESIGN 4.1 to 4.3.

The migrations in db/migrations/ must create exactly these; an integration test
compares the two on a migrated database. Closed value sets are text columns with
a named CHECK constraint, not Postgres ENUM types (DESIGN 4.3).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from datetime import datetime
from typing import Any, get_args

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    Text,
    UniqueConstraint,
)
from sqlalchemy import text as sql_text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from fanchive.models import DatePrecision, Role

# Every constraint and index gets a predictable name, so a later migration can
# drop or replace it by name instead of looking up what Postgres generated.
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

ROLES: tuple[str, ...] = get_args(Role)
DATE_PRECISIONS: tuple[str, ...] = get_args(DatePrecision)

TIMESTAMPTZ = DateTime(timezone=True)


def one_of(column: str, values: Iterable[str]) -> str:
    """SQL for `column IN ('a', 'b')`; values are fixed identifiers, never user input."""
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class SourceRow(Base):
    __tablename__ = "sources"
    __table_args__ = (
        UniqueConstraint("pack", "key"),
        CheckConstraint(one_of("role", ROLES), name="role"),
    )

    source_key: Mapped[str] = mapped_column(Text, primary_key=True)
    pack: Mapped[str] = mapped_column(Text)
    key: Mapped[str] = mapped_column(Text)
    type: Mapped[str] = mapped_column(Text)
    platform: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text)
    name: Mapped[dict[str, str]] = mapped_column(JSONB)


class CrawlRunRow(Base):
    __tablename__ = "crawl_runs"

    source_key: Mapped[str] = mapped_column(
        Text, ForeignKey("sources.source_key"), primary_key=True
    )
    run_id: Mapped[str] = mapped_column(Text, primary_key=True)
    raw_dir: Mapped[str] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(TIMESTAMPTZ)
    finished_at: Mapped[datetime] = mapped_column(TIMESTAMPTZ)
    crawl_counts: Mapped[dict[str, int]] = mapped_column(JSONB)
    loaded_at: Mapped[datetime] = mapped_column(TIMESTAMPTZ)
    load_counts: Mapped[dict[str, int]] = mapped_column(JSONB)


class AliasRow(Base):
    __tablename__ = "aliases"

    pack: Mapped[str] = mapped_column(Text, primary_key=True)
    entity_id: Mapped[str] = mapped_column(Text, primary_key=True)
    lang: Mapped[str] = mapped_column(Text, primary_key=True)
    alias: Mapped[str] = mapped_column(Text, primary_key=True)


class DocumentRow(Base):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("source_key", "external_id"),
        CheckConstraint(one_of("role", ROLES), name="role"),
        CheckConstraint(one_of("date_precision", DATE_PRECISIONS), name="date_precision"),
        # DESIGN 6: a match offset in text_norm is the highlight offset in text.
        CheckConstraint("char_length(text_norm) = char_length(text)", name="text_norm_same_length"),
        # The same for titles; the first half refuses a title with no title_norm (DESIGN 4.3).
        CheckConstraint(
            "(title IS NULL) = (title_norm IS NULL)"
            " AND (title IS NULL OR char_length(title_norm) = char_length(title))",
            name="title_norm_same_length",
        ),
        Index(None, "published_at"),
        Index(None, "platform"),
        Index(None, "role"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=sql_text("gen_random_uuid()")
    )
    platform: Mapped[str] = mapped_column(Text)
    source_key: Mapped[str] = mapped_column(Text, ForeignKey("sources.source_key"))
    external_id: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    archive_url: Mapped[str | None] = mapped_column(Text)
    via: Mapped[str | None] = mapped_column(Text)
    origin_id: Mapped[str | None] = mapped_column(Text)
    author_name: Mapped[str | None] = mapped_column(Text)
    author_hash: Mapped[str | None] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text)
    is_featured: Mapped[bool]
    curated_by: Mapped[str | None] = mapped_column(Text)
    engagement: Mapped[dict[str, int]] = mapped_column(JSONB)
    title: Mapped[str | None] = mapped_column(Text)
    title_norm: Mapped[str | None] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    text_norm: Mapped[str] = mapped_column(Text)
    lang: Mapped[str] = mapped_column(Text)
    published_at: Mapped[datetime] = mapped_column(TIMESTAMPTZ)
    date_precision: Mapped[str] = mapped_column(Text)
    entities: Mapped[list[str]] = mapped_column(ARRAY(Text))
    media: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    raw_path: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(Text)
    fetched_at: Mapped[datetime] = mapped_column(TIMESTAMPTZ)
    parser_version: Mapped[str] = mapped_column(Text)
