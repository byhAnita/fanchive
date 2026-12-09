"""create_app(engine, settings): the API with its error shapes, CORS and cache headers
(DESIGN 8.1, 8.3)."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from importlib.metadata import version

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError

from fanchive.api.routes import router
from fanchive.api.schemas import ServiceUnavailable
from fanchive.api.settings import ApiSettings
from fanchive.search.service import BadQuery, SearchTimeout

log = logging.getLogger(__name__)


def create_app(engine: Engine, settings: ApiSettings | None = None) -> FastAPI:
    app = FastAPI(
        title="Fanchive API",
        version=version("fanchive"),
        openapi_url="/api/openapi.json",
        docs_url="/api/docs",
        redoc_url=None,
    )
    app.state.engine = engine
    app.state.settings = settings or ApiSettings()
    app.include_router(router)

    app.add_exception_handler(BadQuery, _bad_query)
    app.add_exception_handler(SearchTimeout, _search_timeout)
    app.add_exception_handler(OperationalError, _database_down)
    app.middleware("http")(_cache_control)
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


async def _database_down(request: Request, exc: Exception) -> JSONResponse:
    """No connection: 503, not a bare 500, and the driver's message stays in the log."""
    log.warning("database unavailable on %s: %s", request.url.path, exc)
    body = ServiceUnavailable(detail="the database does not answer", type="database_unavailable")
    return _unavailable(body)


async def _cache_control(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """`no-store` unless an endpoint marked its successful response cacheable."""
    response = await call_next(request)
    if "Cache-Control" not in response.headers:  # error responses never have it
        response.headers["Cache-Control"] = "no-store"
    return response
