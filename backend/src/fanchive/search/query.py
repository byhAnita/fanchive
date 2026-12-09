"""SearchQuery: what a search asks for, checked before any SQL is built (DESIGN 7.1).

Terms come in as typed and leave folded by the one normalize() (DESIGN 6), so a
term in traditional characters finds simplified text. The regex is only passed
through simplify(): case-folding a pattern would turn \\D into \\d.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from fanchive.models import Role
from fanchive.normalize.dates import SHANGHAI
from fanchive.normalize.text import normalize, simplify

MAX_TERMS = 10
MAX_TERM_LEN = 50  # code points, as typed
MAX_REGEX_LEN = 200
MAX_FILTER_VALUES = 20
MAX_PAGE_SIZE = 50
FIRST_YEAR = 1900
LAST_YEAR = 2100

Terms = Annotated[list[str], Field(max_length=MAX_TERMS)]
Filter = Annotated[list[str], Field(max_length=MAX_FILTER_VALUES)]
Year = Annotated[int, Field(ge=FIRST_YEAR, le=LAST_YEAR)]


class SearchQuery(BaseModel):
    """Field aliases are the names the API and the CLI use (`all`, `from`, ...)."""

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    all_terms: Terms = Field(default=[], alias="all")
    any_terms: Terms = Field(default=[], alias="any")
    not_terms: Terms = Field(default=[], alias="not")
    regex: str | None = Field(default=None, min_length=1, max_length=MAX_REGEX_LEN)
    year_from: Year | None = Field(default=None, alias="from")
    year_to: Year | None = Field(default=None, alias="to")
    platform: Filter = []
    source: Filter = []
    role: Annotated[list[Role], Field(max_length=MAX_FILTER_VALUES)] = []
    lang: Filter = []
    sort: Literal["newest", "oldest"] = "newest"
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=MAX_PAGE_SIZE)

    @field_validator("all_terms", "any_terms", "not_terms")
    @classmethod
    def _fold_terms(cls, terms: list[str]) -> list[str]:
        """Trimmed, checked for length as typed, then folded and trimmed again.
        A term that folds to nothing (an emoji code like [xin] becomes spaces) is
        refused: dropping it would quietly widen the query."""
        folded = []
        for term in terms:
            typed = term.strip()
            if len(typed) > MAX_TERM_LEN:
                raise ValueError(f"a term is longer than {MAX_TERM_LEN} characters: {typed!r}")
            norm = normalize(typed).strip()
            if not norm:
                raise ValueError(f"the term {term!r} has nothing to search for once normalized")
            folded.append(norm)
        return folded

    @field_validator("regex")
    @classmethod
    def _simplify_regex(cls, pattern: str | None) -> str | None:
        return None if pattern is None else simplify(pattern)

    @model_validator(mode="after")
    def _years_in_order(self) -> Self:
        if self.year_from is not None and self.year_to is not None:
            if self.year_from > self.year_to:
                raise ValueError(f"from {self.year_from} is after to {self.year_to}")
        return self

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size

    def published_from(self) -> datetime | None:
        """The first instant of year_from in Asia/Shanghai, in UTC."""
        return None if self.year_from is None else _new_year(self.year_from)

    def published_before(self) -> datetime | None:
        """The first instant after year_to in Asia/Shanghai, in UTC (exclusive bound)."""
        return None if self.year_to is None else _new_year(self.year_to + 1)


def _new_year(year: int) -> datetime:
    return datetime(year, 1, 1, tzinfo=SHANGHAI).astimezone(UTC)
