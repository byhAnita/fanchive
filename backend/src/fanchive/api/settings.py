"""API settings from the environment, read in one function (DESIGN 8.3).

DATABASE_URL is read by db.engine.database_url(), like every other command.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import urlsplit

DEFAULT_SEARCH_TIMEOUT_MS = 2000


class SettingsError(ValueError):
    """An environment variable the API reads has a value it refuses."""


@dataclass(frozen=True)
class ApiSettings:
    cors_origins: tuple[str, ...] = ()
    search_timeout_ms: int = DEFAULT_SEARCH_TIMEOUT_MS


def read_settings(env: Mapping[str, str] = os.environ) -> ApiSettings:
    return ApiSettings(
        cors_origins=_origins(env.get("API_CORS_ORIGINS", "")),
        search_timeout_ms=_timeout(env.get("SEARCH_TIMEOUT_MS")),
    )


def _origins(value: str) -> tuple[str, ...]:
    """Comma-separated origins, each exactly as a browser sends it in `Origin`.
    A trailing slash or a path would never equal that header, so CORS would fail
    with no error on the server: refused here instead."""
    origins = []
    for item in (part.strip() for part in value.split(",")):
        if not item:
            continue
        if item == "*":
            raise SettingsError("API_CORS_ORIGINS: '*' is refused; list the PWA origins")
        parts = urlsplit(item)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise SettingsError(f"API_CORS_ORIGINS: {item!r} is not http(s)://host[:port]")
        if parts.path or parts.query or parts.fragment:
            raise SettingsError(f"API_CORS_ORIGINS: {item!r} has a path; an origin has none")
        origins.append(item)
    return tuple(origins)


def _timeout(value: str | None) -> int:
    if value is None or not value.strip():
        return DEFAULT_SEARCH_TIMEOUT_MS
    try:
        ms = int(value)
    except ValueError:
        raise SettingsError(f"SEARCH_TIMEOUT_MS: {value!r} is not a whole number") from None
    if ms <= 0:  # Postgres reads 0 as "no timeout"
        raise SettingsError(f"SEARCH_TIMEOUT_MS: {ms} must be above 0")
    return ms
