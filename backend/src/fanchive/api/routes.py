"""The endpoints (DESIGN 8). Synchronous on purpose: search() and the engine are,
and FastAPI runs a `def` endpoint in its worker thread pool (DESIGN 8.3)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import Engine

from fanchive.api.catalog import get_document, list_sources, ping
from fanchive.api.ratelimit import TokenBucketLimiter, client_key
from fanchive.api.schemas import (
    DocumentOut,
    Health,
    ServiceUnavailable,
    SourceOut,
    TooManyRequests,
)
from fanchive.api.settings import ApiSettings
from fanchive.search.query import SearchQuery
from fanchive.search.service import QueryEncoder, SearchPage, search

CACHE_PUBLIC = "public, max-age=60"  # data changes only when a load or import runs

# Every endpoint can answer 503 (app.py); declared here so the OpenAPI schema, and
# the web app's types made from it, carry the body's shape.
router = APIRouter(
    prefix="/api",
    responses={503: {"model": ServiceUnavailable, "description": "the service cannot answer"}},
)


def _engine(request: Request) -> Engine:
    engine: Engine = request.app.state.engine  # Starlette's state is untyped
    return engine


def _settings(request: Request) -> ApiSettings:
    settings: ApiSettings = request.app.state.settings
    return settings


def _cacheable(response: Response) -> None:
    """Marks a successful response as cacheable; errors get `no-store` in app.py."""
    response.headers["Cache-Control"] = CACHE_PUBLIC


def _search_limit(request: Request) -> None:
    """One token per search for this client (DESIGN 11.3); RateLimited -> 429 in app.py."""
    limiter: TokenBucketLimiter = request.app.state.search_limiter
    limiter.check(client_key(request.client.host if request.client else None))


EngineDep = Annotated[Engine, Depends(_engine)]
Cacheable = Depends(_cacheable)


@router.get(
    "/search",
    dependencies=[Depends(_search_limit), Cacheable],
    responses={429: {"model": TooManyRequests, "description": "too many searches"}},
)
def search_documents(
    request: Request,
    query: Annotated[SearchQuery, Query()],
    engine: EngineDep,
    settings: Annotated[ApiSettings, Depends(_settings)],
) -> SearchPage:
    encoder: QueryEncoder | None = request.app.state.encoder
    return search(engine, query, timeout_ms=settings.search_timeout_ms, encoder=encoder)


@router.get("/documents/{doc_id}", dependencies=[Cacheable])
def read_document(doc_id: uuid.UUID, engine: EngineDep) -> DocumentOut:
    document = get_document(engine, doc_id)
    if document is None:
        raise HTTPException(status_code=404, detail="no document with this id")
    return document


@router.get("/sources", dependencies=[Cacheable])
def read_sources(engine: EngineDep) -> list[SourceOut]:
    return list_sources(engine)


@router.get("/health")
def health(engine: EngineDep) -> Health:
    ping(engine)  # no connection: OperationalError, 503 through the handler in app.py
    return Health(status="ok")
