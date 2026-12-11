"""Hybrid ranking for one free-text query (DESIGN 10.1, 3-2 details).

Two ranked lists, fused by reciprocal rank fusion (RRF):
- keyword: the query through normalize(), split on spaces; documents that match any
  term, most terms matched first, then newest;
- vector: the query's embedding against the stored ones for one model, by cosine
  distance (pgvector's <=>).
RRF scores each document 1/(k + rank) in each list it is in and sums them. It needs
no score calibration between the lists, which is why it is the usual first fusion.
Filters (years, sources, ...) come from a SearchQuery and apply to both lists.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import ColumnElement, Connection, Integer, bindparam, case, cast, or_, select

from fanchive.db.tables import EmbeddingRow, Vector
from fanchive.normalize.text import normalize
from fanchive.search.query import SearchQuery
from fanchive.search.sql import DOCS, conditions, contains_term

LIST_SIZE = 50
RRF_K = 60

Ranked = list[tuple[uuid.UUID, datetime]]  # id and published_at, best first


def query_terms(query: str) -> list[str]:
    return normalize(query).split()


def _filters(filters: SearchQuery) -> list[ColumnElement[bool]]:
    if filters.all_terms or filters.any_terms or filters.not_terms or filters.regex:
        raise ValueError("hybrid search takes filters only; the query text is separate")
    return conditions(filters)


def keyword_list(
    conn: Connection, query: str, filters: SearchQuery, limit: int = LIST_SIZE
) -> Ranked:
    terms = query_terms(query)
    if not terms:
        return []
    matched = sum((case((contains_term(t), 1), else_=0) for t in terms), start=cast(0, Integer))
    stmt = (
        select(DOCS.c.id, DOCS.c.published_at)
        .where(*_filters(filters), or_(*(contains_term(t) for t in terms)))
        .order_by(matched.desc(), DOCS.c.published_at.desc(), DOCS.c.id.desc())
        .limit(limit)
    )
    return [(row.id, row.published_at) for row in conn.execute(stmt)]


def vector_list(
    conn: Connection,
    query_vector: Sequence[float],
    model: str,
    filters: SearchQuery,
    limit: int = LIST_SIZE,
) -> Ranked:
    emb = EmbeddingRow.__table__
    distance = emb.c.embedding.op("<=>")(
        cast(bindparam("query_vector", list(query_vector), type_=Vector()), Vector())
    )
    stmt = (
        select(DOCS.c.id, DOCS.c.published_at)
        .join(emb, emb.c.document_id == DOCS.c.id)
        .where(emb.c.model == model, *_filters(filters))
        .order_by(distance, DOCS.c.id)
        .limit(limit)
    )
    return [(row.id, row.published_at) for row in conn.execute(stmt)]


def rrf(lists: Sequence[Ranked], k: int = RRF_K) -> Ranked:
    """Fused order: highest summed 1/(k + rank) first (rank counts from 1), ties newest."""
    scores: dict[uuid.UUID, float] = {}
    dates: dict[uuid.UUID, datetime] = {}
    for ranked in lists:
        for rank, (doc_id, published_at) in enumerate(ranked, 1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
            dates[doc_id] = published_at
    order = sorted(scores, key=lambda d: (scores[d], dates[d], d.int), reverse=True)
    return [(d, dates[d]) for d in order]
