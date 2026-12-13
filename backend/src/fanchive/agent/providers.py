"""The LLM providers the server may call, as a fixed list in code (DESIGN 10.1, 3-3 details).

This list is the SSRF guard: no request field and no env variable can point the
server at another address. It is not a secret, so it lives in git where it is
reviewed. Adding a provider is an entry here, not code.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

PER_MILLION = 1_000_000


@dataclass(frozen=True)
class Price:
    """USD per 1M tokens at the provider's base (off-peak) rate."""

    cached_input: float
    input: float
    output: float


@dataclass(frozen=True)
class Provider:
    name: str
    display_name: str  # what the PWA shows
    base_url: str  # no trailing slash; the client appends /chat/completions
    models: Mapping[str, Price]
    default_model: str
    prices_read: str  # the date the price table was copied from the provider's page
    key_url: str  # where a visitor makes a key; the PWA's guide links here
    # Fields added to every request body, e.g. the switch that turns thinking off.
    extra_body: Mapping[str, Any] = field(default_factory=dict)
    # Weekday (Monday = 0..4) UTC hour windows [start, end) charged at peak_multiplier.
    peak_hours_utc: tuple[tuple[int, int], ...] = ()
    peak_multiplier: float = 1.0


# api-docs.deepseek.com, read 2026-12-12: pricing, JSON mode, thinking mode, chat
# completion. Thinking is on by default; `thinking: disabled` is the documented switch.
DEEPSEEK = Provider(
    name="deepseek",
    display_name="DeepSeek",
    base_url="https://api.deepseek.com",
    models={
        "deepseek-flash": Price(cached_input=0.003, input=0.15, output=0.60),
        "deepseek-v4-pro": Price(cached_input=0.022, input=0.66, output=1.98),
    },
    default_model="deepseek-flash",
    prices_read="2026-12-12",
    # the "apply for an API key" link on api-docs.deepseek.com, read 2026-12-13
    key_url="https://platform.deepseek.com/api_keys",
    extra_body={"thinking": {"type": "disabled"}},
    peak_hours_utc=((1, 4), (6, 10)),  # Chinese public holidays are not modelled
    peak_multiplier=2.0,
)

PROVIDERS: Mapping[str, Provider] = {p.name: p for p in (DEEPSEEK,)}


def is_peak(provider: Provider, at: datetime) -> bool:
    utc = at.astimezone(UTC)
    if utc.weekday() >= 5:
        return False
    return any(start <= utc.hour < end for start, end in provider.peak_hours_utc)


def estimate_cost(
    provider: Provider,
    model: str,
    input_tokens: int | None,
    cached_input_tokens: int | None,
    output_tokens: int | None,
    at: datetime,
) -> float | None:
    """USD, an estimate from the price table and the time of the request; None when
    a token count is unknown (shown as a dash, never as 0)."""
    if input_tokens is None or output_tokens is None:
        return None
    price = provider.models[model]
    cached = cached_input_tokens or 0
    base = (
        cached * price.cached_input
        + (input_tokens - cached) * price.input
        + output_tokens * price.output
    ) / PER_MILLION
    cost = base * (provider.peak_multiplier if is_peak(provider, at) else 1.0)
    return round(cost, 9)  # prices are whole nano-dollars per token: this drops float noise
