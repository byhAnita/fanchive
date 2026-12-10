"""archive.json for static mode (DESIGN 11.2): the API's own answers, written once.

Nothing here decides what the public sees or in which order: `sources` is
list_sources(), `documents` is get_document() for every id (so the DESIGN 5.3 privacy
rules apply by construction), and `rows` is search() with an empty query in the
API's `oldest` order. The browser only filters rows by equality and slices pages.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from importlib.metadata import version
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import Engine

from fanchive.api.catalog import get_document, list_sources
from fanchive.api.schemas import DocumentOut, SourceOut
from fanchive.normalize.dates import SHANGHAI
from fanchive.search.query import MAX_PAGE_SIZE, SearchQuery
from fanchive.search.service import SearchResult, search

ARCHIVE_VERSION: Literal[1] = 1  # the PWA refuses any other; bump on a breaking change


class ArchiveRow(SearchResult):
    """A list row as /api/search sends it, plus its Asia/Shanghai calendar year: the
    same year the search filter counts, so the browser never computes one."""

    year: int


class Archive(BaseModel):
    version: Literal[1]
    exported_at: datetime
    api_version: str
    sources: list[SourceOut]
    documents: list[DocumentOut]  # same order as rows
    rows: list[ArchiveRow]  # the API's `oldest` order; `newest` is this list reversed


class ExportError(Exception):
    """The database changed during the export; run it again."""


def oldest_rows(engine: Engine) -> list[SearchResult]:
    """Every document as a list row, paged through search() like the PWA would."""
    rows: list[SearchResult] = []
    page = 1
    while True:
        q = SearchQuery(sort="oldest", page=page, page_size=MAX_PAGE_SIZE)
        result = search(engine, q)
        rows += result.results
        if not result.results or len(rows) >= result.total:
            break
        page += 1
    if len(rows) != result.total:
        raise ExportError(f"search total {result.total}, rows read {len(rows)}")
    return rows


def build_archive(engine: Engine, *, now: datetime | None = None) -> Archive:
    sources = list_sources(engine)
    rows = oldest_rows(engine)
    documents = []
    for row in rows:
        doc = get_document(engine, row.id)
        if doc is None:
            raise ExportError(f"document {row.id} vanished during the export")
        documents.append(doc)
    if sum(s.documents for s in sources) != len(rows):
        raise ExportError("source counts and rows disagree; was a load running?")
    return Archive(
        version=ARCHIVE_VERSION,
        exported_at=now or datetime.now(UTC),
        api_version=version("fanchive"),
        sources=sources,
        documents=documents,
        rows=[ArchiveRow(**r.model_dump(), year=shanghai_year(r.published_at)) for r in rows],
    )


def shanghai_year(at: datetime) -> int:
    """The calendar year in Asia/Shanghai, matching SearchQuery's year bounds."""
    return at.astimezone(SHANGHAI).year


def archive_bytes(archive: Archive) -> bytes:
    """Compact UTF-8 JSON: one request on a phone, so no indentation."""
    data = archive.model_dump(mode="json")
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def archive_schemas() -> dict[str, Any]:
    """Archive and every model it uses, as OpenAPI components (refs to
    #/components/schemas/...), so the PWA's generated types include them."""
    schema = Archive.model_json_schema(
        ref_template="#/components/schemas/{model}", mode="serialization"
    )
    defs: dict[str, Any] = schema.pop("$defs", {})
    return {**defs, "Archive": schema}
