"""Core data types: the pack entry an adapter is built from, and what parse() returns.

Field meanings are in docs/DESIGN.md section 4.1. The Document here holds only
what a parser can know; the database adds ids and parent links at load time,
and text_norm / content_hash are derived from text by normalize() (step 2).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

Role = Literal["idol", "official", "fanclub", "media", "fan", "unknown"]
DatePrecision = Literal["exact", "day", "month", "year", "unknown"]
# emoticon: an inline smiley picture; kept, never counted as a photo (DESIGN 4.1)
MediaType = Literal["image", "video", "audio", "emoticon"]


class SourceConfig(BaseModel):
    """One entry under `sources:` in a pack. Each adapter subclasses it with its own fields.

    extra="forbid" turns a misspelled key in a pack into an error instead of a silent default.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    type: str
    key: str = Field(pattern=r"^[a-z0-9_]+$")  # names a folder under data/raw/ (DESIGN 5.5)
    role: Role
    name: dict[str, str]
    enabled: bool = True


class MediaRef(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    type: MediaType
    url: str
    archive_url: str | None = None
    local_path: str | None = None
    caption: str | None = None


class Document(BaseModel):
    model_config = ConfigDict(extra="forbid")

    platform: str
    source_key: str
    external_id: str
    url: str
    archive_url: str | None = None
    via: str | None = None
    origin_id: str | None = None
    author_name: str | None = None
    author_hash: str | None = None
    role: Role
    is_featured: bool = False
    curated_by: str | None = None
    engagement: dict[str, int] = Field(default_factory=dict)
    title: str | None = None
    text: str  # may be empty: an images-only post keeps its title and media
    lang: str
    published_at: AwareDatetime
    date_precision: DatePrecision
    entities: list[str] = Field(default_factory=list)
    media: list[MediaRef] = Field(default_factory=list)
    raw_path: str
    fetched_at: AwareDatetime
    parser_version: str

    @field_validator("published_at", "fetched_at")
    @classmethod
    def _to_utc(cls, value: datetime) -> datetime:
        # AwareDatetime has already rejected naive times; store every instant in UTC.
        return value.astimezone(UTC)
