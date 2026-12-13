"""API settings from the environment, read in one function (DESIGN 8.3).

DATABASE_URL is read by db.engine.database_url(), like every other command.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import get_args
from urllib.parse import urlsplit

from fanchive.agent.verify import Context
from fanchive.embed.specs import SPECS

DEFAULT_SEARCH_TIMEOUT_MS = 2000
DEFAULT_SEARCH_RATE_PER_MINUTE = 30  # DESIGN 11.3, 2b-3 details
DEFAULT_SEARCH_BURST = 30
DEFAULT_AGENT_RATE_PER_MINUTE = 5  # DESIGN 10.1, 3-3 details
DEFAULT_AGENT_BURST = 5
DEFAULT_AGENT_MAX_CONCURRENT = 4


class SettingsError(ValueError):
    """An environment variable the API reads has a value it refuses."""


@dataclass(frozen=True)
class ApiSettings:
    cors_origins: tuple[str, ...] = ()
    search_timeout_ms: int = DEFAULT_SEARCH_TIMEOUT_MS
    search_rate_per_minute: int = DEFAULT_SEARCH_RATE_PER_MINUTE
    search_burst: int = DEFAULT_SEARCH_BURST
    # The model the semantic sort embeds queries with, loaded at startup by
    # `fanchive serve`; None = the semantic sort is off (DESIGN 10.1, 3-2b step 2).
    semantic_model: str | None = None
    models_dir: Path | None = None
    # The fact-check route; off unless AGENT_ENABLED=1 (DESIGN 10.1, 3-3 details).
    agent_enabled: bool = False
    agent_rate_per_minute: int = DEFAULT_AGENT_RATE_PER_MINUTE
    agent_burst: int = DEFAULT_AGENT_BURST
    agent_max_concurrent: int = DEFAULT_AGENT_MAX_CONCURRENT
    # What the model is given: the whole archive (default) or retrieved posts; the
    # rollback to v0.5.0's behaviour (DESIGN 10.1, 3-6 details).
    agent_context: Context = "all"


def read_settings(env: Mapping[str, str] = os.environ) -> ApiSettings:
    semantic_model, models_dir = _semantic(env)
    return ApiSettings(
        cors_origins=_origins(env.get("API_CORS_ORIGINS", "")),
        search_timeout_ms=_positive("SEARCH_TIMEOUT_MS", env, DEFAULT_SEARCH_TIMEOUT_MS),
        search_rate_per_minute=_positive(
            "SEARCH_RATE_PER_MINUTE", env, DEFAULT_SEARCH_RATE_PER_MINUTE
        ),
        search_burst=_positive("SEARCH_BURST", env, DEFAULT_SEARCH_BURST),
        semantic_model=semantic_model,
        models_dir=models_dir,
        agent_enabled=_switch("AGENT_ENABLED", env),
        agent_rate_per_minute=_positive(
            "AGENT_RATE_PER_MINUTE", env, DEFAULT_AGENT_RATE_PER_MINUTE
        ),
        agent_burst=_positive("AGENT_BURST", env, DEFAULT_AGENT_BURST),
        agent_max_concurrent=_positive("AGENT_MAX_CONCURRENT", env, DEFAULT_AGENT_MAX_CONCURRENT),
        agent_context=_context(env),
    )


def _context(env: Mapping[str, str]) -> Context:
    value = env.get("AGENT_CONTEXT", "").strip() or "all"
    for choice in get_args(Context):
        if value == choice:
            return choice  # type: ignore[no-any-return]
    raise SettingsError(f"AGENT_CONTEXT: {value!r} must be all or retrieved")


def _switch(name: str, env: Mapping[str, str]) -> bool:
    """ "1" on, "0" or unset off; anything else is refused rather than guessed."""
    value = env.get(name, "").strip()
    if value in ("", "0"):
        return False
    if value == "1":
        return True
    raise SettingsError(f"{name}: {value!r} must be 1 or 0")


def _semantic(env: Mapping[str, str]) -> tuple[str | None, Path | None]:
    """SEMANTIC_MODEL must name a spec and needs MODELS_DIR; MODELS_DIR alone is
    harmless (the CLI's other commands read it too)."""
    name = env.get("SEMANTIC_MODEL", "").strip() or None
    folder = env.get("MODELS_DIR", "").strip() or None
    if name is not None:
        if name not in SPECS:
            known = ", ".join(sorted(SPECS))
            raise SettingsError(f"SEMANTIC_MODEL: {name!r} is not a model spec ({known})")
        if folder is None:
            raise SettingsError("SEMANTIC_MODEL is set but MODELS_DIR is not")
    return name, Path(folder) if folder else None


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


def _positive(name: str, env: Mapping[str, str], default: int) -> int:
    """A whole number above 0, or the default when unset. 0 is refused: Postgres
    reads a 0 timeout as "no timeout", and a 0 rate would refuse every search."""
    value = env.get(name)
    if value is None or not value.strip():
        return default
    try:
        number = int(value)
    except ValueError:
        raise SettingsError(f"{name}: {value!r} is not a whole number") from None
    if number <= 0:
        raise SettingsError(f"{name}: {number} must be above 0")
    return number
