"""Shared test helpers: a fake clock, fetchers on a fake transport, no real network."""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest

from fanchive.fetch.http import Fetcher
from fanchive.fetch.limiter import RateLimiter

Handler = Callable[[httpx.Request], httpx.Response]


class FakeClock:
    """time.monotonic and time.sleep in one: sleeping moves the clock, and is recorded."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def make_fetcher(clock: FakeClock) -> Callable[..., Fetcher]:
    def make(handler: Handler, delay_s: float = 3.0) -> Fetcher:
        limiter = RateLimiter(delay_s, clock=clock, sleep=clock.sleep)
        return Fetcher(limiter, transport=httpx.MockTransport(handler), sleep=clock.sleep)

    return make


@pytest.fixture(autouse=True)
def _no_real_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """CLAUDE.md: never call live platforms in tests. A real httpx transport fails here."""

    def refuse(self: httpx.HTTPTransport, request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"test tried the real network: {request.method} {request.url}")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", refuse)
