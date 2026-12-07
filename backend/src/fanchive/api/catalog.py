"""Reads behind /api/documents, /api/sources and /api/health (DESIGN 8.2).

The privacy rules of DESIGN 5.3 are applied here, where a row becomes a response.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from typing import Any

from sqlalchemy import Date, Engine, Integer, cast, extract, func, literal_column, select

from fanchive.api.schemas import DocumentOut, SourceOut, YearCount
from fanchive.db.tables import DocumentRow, SourceRow
from fanchive.normalize.dates import SHANGHAI

NAMED_ROLES = frozenset({"idol", "official", "fanclub", "media"})  # author_name shown
FULL_TEXT_ROLES = frozenset({"idol", "official"})  # full text shown; featured ones too

_DOCUMENT_COLUMNS = [
    getattr(DocumentRow, name)
    for name in DocumentOut.model_fields
    if name not in ("text_withheld",)  # computed below, not a column
]


def public_document(row: Mapping[str, Any]) -> DocumentOut:
    """A stored row as the public may see it."""
    full_text = row["role"] in FULL_TEXT_ROLES or row["is_featured"]
    return DocumentOut.model_validate(
        {
            **row,
            "text": row["text"] if full_text else None,
            "text_withheld": not full_text,
            "author_name": row["author_name"] if row["role"] in NAMED_ROLES else None,
        }
    )


def get_document(engine: Engine, doc_id: uuid.UUID) -> DocumentOut | None:
    with engine.connect() as conn:
        row = (
            conn.execute(select(*_DOCUMENT_COLUMNS).where(DocumentRow.id == doc_id))
            .mappings()
            .one_or_none()
        )
    return None if row is None else public_document(row)


def list_sources(engine: Engine) -> list[SourceOut]:
    """Every loaded source with its document counts per Asia/Shanghai year."""
    local = func.timezone(SHANGHAI.key, DocumentRow.published_at)  # Shanghai wall time
    year = cast(extract("year", local), Integer)  # extract() gives numeric since Postgres 14
    stmt = (
        select(
            SourceRow.source_key,
            SourceRow.name,
            SourceRow.platform,
            SourceRow.role,
            year.label("year"),
            func.count(DocumentRow.id).label("documents"),
            func.min(cast(local, Date)).label("first"),
            func.max(cast(local, Date)).label("last"),
        )
        .select_from(SourceRow)
        .outerjoin(DocumentRow, DocumentRow.source_key == SourceRow.source_key)
        .group_by(SourceRow.source_key, literal_column("year"))
        .order_by(SourceRow.source_key, literal_column("year"))
    )
    with engine.connect() as conn:
        rows = conn.execute(stmt).mappings().all()
    return _sources(rows)


def _sources(rows: list[Mapping[str, Any]]) -> list[SourceOut]:
    by_key: dict[str, list[Mapping[str, Any]]] = {}
    for row in rows:
        by_key.setdefault(row["source_key"], []).append(row)
    out = []
    for key, group in by_key.items():
        years = [YearCount(year=r["year"], documents=r["documents"]) for r in group if r["year"]]
        firsts = [r["first"] for r in group if r["first"] is not None]
        lasts = [r["last"] for r in group if r["last"] is not None]
        head = group[0]
        out.append(
            SourceOut(
                source_key=key,
                name=head["name"],
                platform=head["platform"],
                role=head["role"],
                documents=sum(y.documents for y in years),
                first=min(firsts, default=None),
                last=max(lasts, default=None),
                years=years,
            )
        )
    return out


def ping(engine: Engine) -> None:
    """Raises a SQLAlchemyError when the database does not answer."""
    with engine.connect() as conn:
        conn.execute(select(1))
