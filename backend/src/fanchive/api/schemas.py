"""Response models (DESIGN 8.2). A column is sent only when a model here names it.

Search responses are search.service.SearchPage, unchanged.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

from fanchive.models import DatePrecision, MediaRef, Role

# Columns of `documents` that no response may carry, whatever its model is called.
# The OpenAPI guard test fails if any response schema names one.
NEVER_SENT = frozenset(
    {
        "text_norm",
        "title_norm",
        "author_hash",
        "raw_path",
        "content_hash",
        "parser_version",
        "fetched_at",
        "engagement",
    }
)


class DocumentOut(BaseModel):
    id: uuid.UUID
    title: str | None
    text: str | None  # null when withheld (DESIGN 5.3)
    text_withheld: bool
    published_at: datetime
    date_precision: DatePrecision
    platform: str
    source_key: str
    role: Role
    lang: str
    url: str
    archive_url: str | None
    via: str | None
    is_featured: bool
    author_name: str | None  # null unless the role is one shown by name (DESIGN 5.3)
    media: list[MediaRef]
    # Neighbours by (published_at, id) across all sources, for the earlier / later
    # buttons (DESIGN 9.2 7a).
    prev_id: uuid.UUID | None
    next_id: uuid.UUID | None


class YearCount(BaseModel):
    year: int  # Asia/Shanghai calendar year, as the search filter counts it
    documents: int


class SourceOut(BaseModel):
    source_key: str
    name: dict[str, str]  # {"zh": ..., "en": ...} from the pack
    platform: str
    role: Role
    documents: int
    first: date | None  # Asia/Shanghai dates; null for a source loaded with no documents
    last: date | None
    years: list[YearCount]


class Health(BaseModel):
    status: Literal["ok"]


class ServiceUnavailable(BaseModel):
    """Every 503 body. The PWA picks its message by `type`, never by `detail` text."""

    detail: str
    type: Literal["database_unavailable", "search_timeout", "semantic_unavailable"]


class TooManyRequests(BaseModel):
    """The 429 body (DESIGN 11.3, 2b-3): the 503 body's shape with its own `type`.
    `Retry-After` carries the wait in whole seconds."""

    detail: str
    type: Literal["rate_limited"]
