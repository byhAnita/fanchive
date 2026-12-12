"""The SQL of a search (DESIGN 7.2). Every user value is a bound parameter.

A term matches a document when it is in the title or in the text. Keyword tests
read `coalesce(title_norm, '')`: most documents have no title, and without it
NOT (in text OR in title) is NOT (false OR NULL), which is NULL, so a `not` term
would drop every untitled document. The regex test reads title_norm as it is:
coalesce would let `^$` match the missing title of every untitled document,
and a NULL inside a positive OR does no harm.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import (
    ColumnElement,
    Integer,
    Label,
    Select,
    cast,
    func,
    not_,
    or_,
    select,
)
from sqlalchemy.dialects.postgresql import JSONPATH

from fanchive.db.tables import DocumentRow
from fanchive.search.query import SearchQuery

DOCS = DocumentRow.__table__


def media_count(media_type: str) -> ColumnElement[int]:
    """How many of the document's media have this type, counted in Postgres.
    The type is a constant of ours, never user input, so it is part of the path."""
    path = f'$[*] ? (@.type == "{media_type}")'
    matching = func.jsonb_path_query_array(DOCS.c.media, cast(path, JSONPATH))
    return func.jsonb_array_length(matching)


RESULT_COLUMNS = (
    DOCS.c.id,
    DOCS.c.title,
    DOCS.c.title_norm,
    DOCS.c.text,
    DOCS.c.text_norm,
    DOCS.c.published_at,
    DOCS.c.date_precision,
    DOCS.c.platform,
    DOCS.c.source_key,
    DOCS.c.role,
    DOCS.c.url,
    DOCS.c.archive_url,
    media_count("image").label("image_count"),
    media_count("video").label("video_count"),
)


def contains_term(term: str) -> ColumnElement[bool]:
    """strpos, not LIKE: the term is literal, so % _ and \\ in it need no escaping."""
    return or_(
        func.strpos(DOCS.c.text_norm, term) > 0,
        func.strpos(func.coalesce(DOCS.c.title_norm, ""), term) > 0,
    )


def _matches(pattern: str) -> ColumnElement[bool]:
    return or_(
        DOCS.c.text_norm.regexp_match(pattern, flags="i"),  # ~* on Postgres
        DOCS.c.title_norm.regexp_match(pattern, flags="i"),
    )


def conditions(q: SearchQuery) -> list[ColumnElement[bool]]:
    """Filters first, then the match."""
    out: list[ColumnElement[bool]] = []
    if (start := q.published_from()) is not None:
        out.append(DOCS.c.published_at >= start)
    if (stop := q.published_before()) is not None:
        out.append(DOCS.c.published_at < stop)
    for column, values in (
        (DOCS.c.platform, q.platform),
        (DOCS.c.source_key, q.source),
        (DOCS.c.role, q.role),
        (DOCS.c.lang, q.lang),
    ):
        if values:
            out.append(column.in_(values))
    out.extend(contains_term(term) for term in q.all_terms)
    if q.any_terms:
        out.append(or_(*(contains_term(term) for term in q.any_terms)))
    out.extend(not_(contains_term(term)) for term in q.not_terms)
    if q.regex is not None:
        out.append(_matches(q.regex))
    return out


def _regex_bounds(column: ColumnElement[str], pattern: str, label: str) -> list[Label[int]]:
    """1-based start of the first match and 1-based position after it; 0 when none,
    NULL when the column is NULL (Postgres 15+)."""
    return [
        func.regexp_instr(column, pattern, 1, 1, 0, "i", type_=Integer).label(f"{label}_start"),
        func.regexp_instr(column, pattern, 1, 1, 1, "i", type_=Integer).label(f"{label}_end"),
    ]


def page_statement(q: SearchQuery) -> Select[*tuple[Any, ...]]:
    """One page of results, each row carrying the total in `total`."""
    columns: list[ColumnElement[Any]] = [*RESULT_COLUMNS, func.count().over().label("total")]
    if q.regex is not None:
        columns += _regex_bounds(DOCS.c.text_norm, q.regex, "rx_text")
        columns += _regex_bounds(DOCS.c.title_norm, q.regex, "rx_title")
    order = (DOCS.c.published_at.desc(), DOCS.c.id.desc())
    if q.sort == "oldest":
        order = (DOCS.c.published_at.asc(), DOCS.c.id.asc())
    return (
        select(*columns).where(*conditions(q)).order_by(*order).limit(q.page_size).offset(q.offset)
    )


def count_statement(q: SearchQuery) -> Select[int]:
    """The total alone, for a page past the end: it has no rows to carry the count."""
    return select(func.count()).select_from(DOCS).where(*conditions(q))
