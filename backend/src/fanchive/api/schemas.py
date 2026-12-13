"""Response models (DESIGN 8.2). A column is sent only when a model here names it.

Search responses are search.service.SearchPage, unchanged.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from fanchive.agent.prompt import ReplyLang
from fanchive.agent.providers import PROVIDERS
from fanchive.agent.verify import AgentFailureType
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
    type: Literal[
        "database_unavailable",
        "search_timeout",
        "semantic_unavailable",
        "agent_unavailable",
        "agent_busy",
    ]


class TooManyRequests(BaseModel):
    """The 429 body (DESIGN 11.3, 2b-3): the 503 body's shape with its own `type`.
    `Retry-After` carries the wait in whole seconds."""

    detail: str
    type: Literal["rate_limited"]


MAX_CLAIM_CHARS = 300


class VerifyRequest(BaseModel):
    """The body of POST /api/agent/verify (DESIGN 10.1, 3-3 details). The key is not
    here: it comes in the Authorization header, so it never lands in a 422 echo."""

    model_config = ConfigDict(extra="forbid")

    claim: str = Field(min_length=1, max_length=MAX_CLAIM_CHARS)
    provider: str
    model: str | None = None  # None = the provider's default model
    # The page's language: the reason is written in it. Required, no default
    # (DESIGN 10.1, "Reply language from the page").
    lang: ReplyLang

    @field_validator("claim")
    @classmethod
    def _trim(cls, claim: str) -> str:
        claim = claim.strip()
        if not claim:
            raise ValueError("the claim is empty")
        return claim

    @model_validator(mode="after")
    def _known_provider_and_model(self) -> Self:
        """Only the fixed list in agent/providers.py: the SSRF guard."""
        provider = PROVIDERS.get(self.provider)
        if provider is None:
            raise ValueError(f"unknown provider; known: {', '.join(sorted(PROVIDERS))}")
        if self.model is not None and self.model not in provider.models:
            raise ValueError(f"unknown model; known: {', '.join(provider.models)}")
        return self


class ModelOut(BaseModel):
    """One model of a provider, with its base (off-peak) price in USD per 1M tokens."""

    id: str
    default: bool
    input_per_million: float
    cached_input_per_million: float
    output_per_million: float


class ProviderOut(BaseModel):
    """GET /api/agent/providers (DESIGN 10.1, 3-4 details): the PWA's picker, derived
    from agent/providers.py so there is no second list to keep in step."""

    name: str
    display_name: str
    models: list[ModelOut]
    prices_read: str
    key_url: str  # the provider's page for making a key (the PWA's guide)
    peak_multiplier: float  # prices are this many times higher in the provider's peak hours


def providers_out() -> list[ProviderOut]:
    return [
        ProviderOut(
            name=p.name,
            display_name=p.display_name,
            models=[
                ModelOut(
                    id=model_id,
                    default=model_id == p.default_model,
                    input_per_million=price.input,
                    cached_input_per_million=price.cached_input,
                    output_per_million=price.output,
                )
                for model_id, price in p.models.items()
            ],
            prices_read=p.prices_read,
            key_url=p.key_url,
            peak_multiplier=p.peak_multiplier,
        )
        for p in PROVIDERS.values()
    ]


class AgentFailureBody(BaseModel):
    """401, 402, 502 and 504 from the verify route. `attempts`: the LLM calls made,
    each one paid for with the visitor's key."""

    detail: str
    type: Literal["missing_key"] | AgentFailureType
    attempts: int
