"""search(engine, query) -> SearchPage (DESIGN 7.2 to 7.4)."""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import Engine, func, select
from sqlalchemy.exc import DBAPIError

from fanchive.search.query import SearchQuery
from fanchive.search.snippet import Segment, Snippet, Span, find_all, segments, snippet
from fanchive.search.sql import count_statement, page_statement

TIMEOUT_MS = 2000
QUERY_CANCELED = "57014"  # Postgres SQLSTATE: statement_timeout fired
INVALID_REGULAR_EXPRESSION = "2201B"


class SearchError(Exception):
    """A search that returns no page; the message is safe to show to the user."""


class BadQuery(SearchError):
    """Postgres refused the regex; the message is Postgres's own."""


class SearchTimeout(SearchError):
    """The search ran longer than the statement timeout and was cancelled."""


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


def search(engine: Engine, q: SearchQuery, *, timeout_ms: int = TIMEOUT_MS) -> SearchPage:
    """One transaction with its own statement timeout, every statement inside it."""
    try:
        with engine.begin() as conn:
            conn.execute(select(func.set_config("statement_timeout", str(timeout_ms), True)))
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
        results=[_result(row, q) for row in rows],
    )


def _search_error(exc: DBAPIError) -> Exception:
    code = getattr(exc.orig, "sqlstate", None)
    if code == QUERY_CANCELED:
        return SearchTimeout("the search took too long and was stopped; narrow it down")
    if code == INVALID_REGULAR_EXPRESSION:
        diag = getattr(exc.orig, "diag", None)
        return BadQuery(str(getattr(diag, "message_primary", None) or exc.orig))
    return exc


def _keyword_spans(norm: str, q: SearchQuery) -> list[Span]:
    return [span for term in (*q.all_terms, *q.any_terms) for span in find_all(norm, term)]


def _regex_span(row: Mapping[str, Any], label: str) -> list[Span]:
    """The first regex match, from Postgres's own positions (1-based, end exclusive)."""
    start, end = row.get(f"{label}_start"), row.get(f"{label}_end")
    if not start:  # 0: no match; None: no regex, or a NULL title
        return []
    return [(start - 1, end - 1)]


def _result(row: Mapping[str, Any], q: SearchQuery) -> SearchResult:
    text_spans = _keyword_spans(row["text_norm"], q) + _regex_span(row, "rx_text")
    title = None
    if row["title"] is not None:
        title_spans = _keyword_spans(row["title_norm"], q) + _regex_span(row, "rx_title")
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
