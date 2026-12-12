"""search(engine, query) -> SearchPage (DESIGN 7.2 to 7.4), and the semantic sort
(DESIGN 10.1, 3-2b step 2 details): hybrid ranking of `q`, cut to the top 50."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from pydantic import BaseModel
from sqlalchemy import Connection, Engine, RowMapping, func, select
from sqlalchemy.exc import DBAPIError

from fanchive.embed.encoder import Encoded
from fanchive.embed.specs import Kind, ModelSpec
from fanchive.search.hybrid import keyword_list, query_terms, rrf, vector_list
from fanchive.search.query import SearchQuery
from fanchive.search.snippet import Segment, Snippet, Span, find_all, segments, snippet
from fanchive.search.sql import DOCS, RESULT_COLUMNS, count_statement, page_statement

TIMEOUT_MS = 2000
SEMANTIC_TOP = 50  # the ranked list is cut here; it is a ranking, not a match count
QUERY_CANCELED = "57014"  # Postgres SQLSTATE: statement_timeout fired
INVALID_REGULAR_EXPRESSION = "2201B"


class SearchError(Exception):
    """A search that returns no page; the message is safe to show to the user."""


class BadQuery(SearchError):
    """Postgres refused the regex; the message is Postgres's own."""


class SearchTimeout(SearchError):
    """The search ran longer than the statement timeout and was cancelled."""


class SemanticUnavailable(SearchError):
    """sort=semantic, but this server loaded no model (SEMANTIC_MODEL unset)."""


class QueryEncoder(Protocol):
    """What semantic search needs of embed.encoder.Encoder; tests pass a fake."""

    spec: ModelSpec

    def encode(self, texts: Sequence[str], kind: Kind) -> Encoded: ...


class SearchResult(BaseModel):
    id: uuid.UUID
    title: list[Segment] | None
    snippet: Snippet
    published_at: datetime
    date_precision: str
    platform: str
    source_key: str
    role: str
    url: str
    archive_url: str | None
    image_count: int  # emoticons are not images (DESIGN 9.2 7a)
    video_count: int


class SearchPage(BaseModel):
    total: int
    page: int
    page_size: int
    results: list[SearchResult]


def search(
    engine: Engine,
    q: SearchQuery,
    *,
    timeout_ms: int = TIMEOUT_MS,
    encoder: QueryEncoder | None = None,
) -> SearchPage:
    """One transaction with its own statement timeout, every statement inside it.
    sort=semantic needs the encoder; without one it raises SemanticUnavailable."""
    if q.sort == "semantic":
        return _semantic(engine, q, timeout_ms, encoder)
    try:
        with engine.begin() as conn:
            _set_timeout(conn, timeout_ms)
            # A bad pattern is refused even when no row reaches it: Postgres 16 compiles
            # it while planning (seen on an empty table; a test pins it).
            rows = conn.execute(page_statement(q)).mappings().all()
            if rows:
                total = rows[0]["total"]
            else:
                total = conn.execute(count_statement(q)).scalar_one() if q.page > 1 else 0
    except DBAPIError as exc:
        raise _search_error(exc) from None
    return SearchPage(
        total=total,
        page=q.page,
        page_size=q.page_size,
        results=[_result(row, _query_terms(q)) for row in rows],
    )


def _set_timeout(conn: Connection, timeout_ms: int) -> None:
    conn.execute(select(func.set_config("statement_timeout", str(timeout_ms), True)))


def _semantic(
    engine: Engine, q: SearchQuery, timeout_ms: int, encoder: QueryEncoder | None
) -> SearchPage:
    if encoder is None:
        raise SemanticUnavailable("semantic search is not available on this server")
    if q.q is None:  # SearchQuery refuses this; kept for the type checker
        raise ValueError("sort=semantic needs q")
    vector = encoder.encode([q.q], "query").vectors[0].tolist()  # before the transaction
    try:
        with engine.begin() as conn:
            _set_timeout(conn, timeout_ms)
            lists = [
                keyword_list(conn, q.q, q),
                vector_list(conn, vector, encoder.spec.name, q),
            ]
            ranked = [doc_id for doc_id, _ in rrf(lists)[:SEMANTIC_TOP]]
            page_ids = ranked[q.offset : q.offset + q.page_size]
            rows = []
            if page_ids:
                stmt = select(*RESULT_COLUMNS).where(DOCS.c.id.in_(page_ids))
                by_id = {row["id"]: row for row in conn.execute(stmt).mappings()}
                rows = [by_id[doc_id] for doc_id in page_ids]
    except DBAPIError as exc:
        raise _search_error(exc) from None
    terms = query_terms(q.q)
    return SearchPage(
        total=len(ranked),
        page=q.page,
        page_size=q.page_size,
        results=[_result(row, terms) for row in rows],
    )


def _search_error(exc: DBAPIError) -> Exception:
    code = getattr(exc.orig, "sqlstate", None)
    if code == QUERY_CANCELED:
        return SearchTimeout("the search took too long and was stopped; narrow it down")
    if code == INVALID_REGULAR_EXPRESSION:
        diag = getattr(exc.orig, "diag", None)
        return BadQuery(str(getattr(diag, "message_primary", None) or exc.orig))
    return exc


def _query_terms(q: SearchQuery) -> list[str]:
    """The terms a keyword search marks: `not` terms are never in a hit."""
    return [*q.all_terms, *q.any_terms]


def _keyword_spans(norm: str, terms: Sequence[str]) -> list[Span]:
    return [span for term in terms for span in find_all(norm, term)]


def _regex_span(row: RowMapping, label: str) -> list[Span]:
    """The first regex match, from Postgres's own positions (1-based, end exclusive)."""
    start: int | None = row.get(f"{label}_start")
    end: int | None = row.get(f"{label}_end")
    if not start or not end:  # 0: no match; None: no regex, or a NULL title
        return []
    return [(start - 1, end - 1)]


def _result(row: RowMapping, terms: Sequence[str]) -> SearchResult:
    text_spans = _keyword_spans(row["text_norm"], terms) + _regex_span(row, "rx_text")
    title = None
    if row["title"] is not None:
        title_spans = _keyword_spans(row["title_norm"], terms) + _regex_span(row, "rx_title")
        title = segments(row["title"], title_spans)
    return SearchResult(
        id=row["id"],
        title=title,
        snippet=snippet(row["text"], text_spans),
        published_at=row["published_at"],
        date_precision=row["date_precision"],
        platform=row["platform"],
        source_key=row["source_key"],
        role=row["role"],
        url=row["url"],
        archive_url=row["archive_url"],
        image_count=row["image_count"],
        video_count=row["video_count"],
    )
