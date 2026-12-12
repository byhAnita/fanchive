"""create_app(engine, settings): the API with its error shapes, CORS, cache headers,
charset and the search rate limit (DESIGN 8.1, 8.3, 11.3)."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from importlib.metadata import version

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError

from fanchive.api.ratelimit import RateLimited, TokenBucketLimiter
from fanchive.api.routes import router
from fanchive.api.schemas import ServiceUnavailable, TooManyRequests
from fanchive.api.settings import ApiSettings
from fanchive.search.service import BadQuery, QueryEncoder, SearchTimeout, SemanticUnavailable

log = logging.getLogger(__name__)


def create_app(
    engine: Engine, settings: ApiSettings | None = None, encoder: QueryEncoder | None = None
) -> FastAPI:
    """`encoder`: the loaded model for sort=semantic (`fanchive serve` loads it from
    the settings); None turns that sort off with a 503 (DESIGN 10.1, 3-2b step 2)."""
    app = FastAPI(
        title="Fanchive API",
        version=version("fanchive"),
        openapi_url="/api/openapi.json",
        docs_url="/api/docs",
        redoc_url=None,
    )
    app.state.engine = engine
    app.state.settings = settings or ApiSettings()
    app.state.encoder = encoder
    app.state.search_limiter = TokenBucketLimiter(
        per_minute=app.state.settings.search_rate_per_minute,
        burst=app.state.settings.search_burst,
    )
    app.include_router(router)

    app.add_exception_handler(BadQuery, _bad_query)
    app.add_exception_handler(SearchTimeout, _search_timeout)
    app.add_exception_handler(SemanticUnavailable, _semantic_unavailable)
    app.add_exception_handler(OperationalError, _database_down)
    app.add_exception_handler(RateLimited, _rate_limited)
    app.middleware("http")(_response_headers)
    # Responses from the exception handlers pass through this middleware too, so a
    # 422 carries CORS headers and the PWA can read the detail it shows by a field.
    if app.state.settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(app.state.settings.cors_origins),
            allow_methods=["GET"],
        )
    return app


async def _bad_query(request: Request, exc: Exception) -> JSONResponse:
    """Postgres refused the regex: the same shape as FastAPI's own 422 (DESIGN 8.1)."""
    detail = [{"type": "bad_regex", "loc": ["query", "regex"], "msg": str(exc)}]
    return JSONResponse({"detail": detail}, status_code=422)


def _unavailable(body: ServiceUnavailable) -> JSONResponse:
    return JSONResponse(body.model_dump(), status_code=503)


async def _search_timeout(request: Request, exc: Exception) -> JSONResponse:
    return _unavailable(ServiceUnavailable(detail=str(exc), type="search_timeout"))


async def _semantic_unavailable(request: Request, exc: Exception) -> JSONResponse:
    return _unavailable(ServiceUnavailable(detail=str(exc), type="semantic_unavailable"))


async def _database_down(request: Request, exc: Exception) -> JSONResponse:
    """No connection: 503, not a bare 500, and the driver's message stays in the log."""
    log.warning("database unavailable on %s: %s", request.url.path, exc)
    body = ServiceUnavailable(detail="the database does not answer", type="database_unavailable")
    return _unavailable(body)


async def _rate_limited(request: Request, exc: Exception) -> JSONResponse:
    retry_after = exc.retry_after if isinstance(exc, RateLimited) else 60
    body = TooManyRequests(detail=str(exc), type="rate_limited")
    return JSONResponse(
        body.model_dump(), status_code=429, headers={"Retry-After": str(retry_after)}
    )


async def _response_headers(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """`no-store` unless an endpoint marked its successful response cacheable, and
    `charset=utf-8` on JSON: without it a browser opening the API directly may guess
    a legacy encoding (Safari on a Chinese-locale iPhone guesses GBK, DESIGN 11.3)."""
    response = await call_next(request)
    if "Cache-Control" not in response.headers:  # error responses never have it
        response.headers["Cache-Control"] = "no-store"
    if response.headers.get("Content-Type") == "application/json":
        response.headers["Content-Type"] = "application/json; charset=utf-8"
    return response
