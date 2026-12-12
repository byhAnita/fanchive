"""One provider-agnostic call to an OpenAI-compatible chat endpoint (DESIGN 10.1, 3-3).

Plain httpx, no SDK: the call is one POST, and an SDK's automatic retries would
spend the visitor's money without asking. Nothing here retries.

The key is passed in, used for this one request and never stored or logged. The
provider's error body is never read into a message: it could repeat part of the key.
"""

from __future__ import annotations

import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from fanchive.agent.providers import Provider

CONNECT_TIMEOUT_S = 5.0
TOTAL_TIMEOUT_S = 45.0

FailureKind = Literal[
    "provider_auth",
    "provider_balance",
    "provider_rate_limited",
    "provider_timeout",
    "provider_error",
]


class LlmError(Exception):
    """The provider did not give an answer. The message is fixed text, safe to show."""

    def __init__(self, kind: FailureKind, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.kind = kind
        self.status = status


@dataclass(frozen=True)
class Usage:
    input_tokens: int | None
    cached_input_tokens: int | None
    output_tokens: int | None


@dataclass(frozen=True)
class LlmReply:
    content: str
    reported_model: str | None  # the response's `model` field, not the one we asked for
    usage: Usage
    latency_ms: int
    finish_reason: str | None = None  # "stop", "length", ...; None if absent
    system_fingerprint: str | None = None  # the provider's build id, when it gives one


def make_client() -> httpx.Client:
    """One client for the server's lifetime (connection reuse). No redirects, and no
    proxy or certificate settings from the environment."""
    return httpx.Client(
        timeout=httpx.Timeout(TOTAL_TIMEOUT_S, connect=CONNECT_TIMEOUT_S),
        follow_redirects=False,
        trust_env=False,
    )


def chat(
    client: httpx.Client,
    provider: Provider,
    model: str,
    key: str,
    messages: Sequence[Mapping[str, str]],
    max_tokens: int,
) -> LlmReply:
    if model not in provider.models:
        raise ValueError(f"{model!r} is not a model of {provider.name}")
    body: dict[str, Any] = {
        "model": model,
        "messages": [dict(m) for m in messages],
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
        "stream": False,
        **provider.extra_body,
    }
    started = time.perf_counter()
    try:
        response = client.post(
            f"{provider.base_url}/chat/completions",
            json=body,
            headers={"Authorization": f"Bearer {key}"},
        )
    except httpx.TimeoutException:
        raise LlmError("provider_timeout", "the provider did not answer in time") from None
    except httpx.HTTPError:
        raise LlmError("provider_error", "the provider could not be reached") from None
    latency_ms = round((time.perf_counter() - started) * 1000)
    if response.status_code != 200:
        raise _failure(response.status_code)
    try:
        data = response.json()
        choice = data["choices"][0]
        content = choice["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise LlmError("provider_error", "the provider's answer had no message", 200) from None
    if not isinstance(content, str):
        content = ""
    return LlmReply(
        content=content,
        reported_model=_text(data.get("model")),
        usage=_usage(data.get("usage")),
        latency_ms=latency_ms,
        finish_reason=_text(choice.get("finish_reason")) if isinstance(choice, dict) else None,
        system_fingerprint=_text(data.get("system_fingerprint")),
    )


def _text(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _failure(status: int) -> LlmError:
    if status in (401, 403):
        return LlmError("provider_auth", "the provider refused this key", status)
    if status == 402:
        return LlmError("provider_balance", "the provider says the key has no balance left", status)
    if status == 429:
        return LlmError("provider_rate_limited", "the provider is limiting this key", status)
    return LlmError("provider_error", f"the provider answered HTTP {status}", status)


def _count(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _usage(raw: object) -> Usage:
    if not isinstance(raw, dict):
        return Usage(None, None, None)
    cached = _count(raw.get("prompt_cache_hit_tokens"))  # DeepSeek's own field
    if cached is None:
        details = raw.get("prompt_tokens_details")
        if isinstance(details, dict):
            cached = _count(details.get("cached_tokens"))  # the OpenAI-format field
    return Usage(
        input_tokens=_count(raw.get("prompt_tokens")),
        cached_input_tokens=cached,
        output_tokens=_count(raw.get("completion_tokens")),
    )
