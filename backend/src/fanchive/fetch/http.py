"""The one HTTP client adapters reach through ctx.get(): rate limit, retries, stop rules.

Policy (DESIGN 5.5): retry connection errors, timeouts, 429 and 5xx gateway
errors with fixed waits; raise NotFound for 404/410; stop on anything else.
The client keeps no cookies and always sends our own user agent.
Tests pass an httpx.MockTransport, so no test touches the network.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from http.cookiejar import Cookie, CookieJar, DefaultCookiePolicy
from importlib.metadata import version
from urllib.request import Request

import httpx

from fanchive.fetch.limiter import RateLimiter

USER_AGENT = f"fanchive/{version('fanchive')} (+https://github.com/byhAnita/fanchive)"
TIMEOUT_S = 30.0
RETRY_STATUS = frozenset({429, 500, 502, 503, 504})
NOT_FOUND_STATUS = frozenset({404, 410})
BACKOFF_S = (10.0, 30.0, 90.0)  # waits before attempts 2, 3 and 4
MAX_RETRY_AFTER_S = 300.0


class _NoCookies(DefaultCookiePolicy):
    """Store no cookie and send none: an adapter sends what its source needs
    from the run's saved responses, so a resumed run sends what a fresh one did."""

    def set_ok(self, cookie: Cookie, request: Request) -> bool:
        return False

    def return_ok(self, cookie: Cookie, request: Request) -> bool:
        return False


class FetchError(RuntimeError):
    """The crawl must stop: a possible block, or retries used up."""


class NotFound(LookupError):
    """404 or 410: the page is gone. The caller decides whether that is fatal."""

    def __init__(self, url: str, status: int) -> None:
        super().__init__(f"HTTP {status} for {url}")
        self.url = url
        self.status = status


@dataclass(frozen=True)
class Response:
    url: str  # as requested
    final_url: str  # after redirects
    status: int
    body: bytes
    content_type: str | None


class Fetcher:
    def __init__(
        self,
        limiter: RateLimiter,
        *,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.limiter = limiter
        self._sleep = sleep
        self._client = httpx.Client(
            transport=transport,
            headers={"User-Agent": USER_AGENT},
            cookies=CookieJar(policy=_NoCookies()),
            timeout=TIMEOUT_S,
            follow_redirects=True,
        )

    def close(self) -> None:
        self._client.close()

    def get(self, url: str, *, headers: Mapping[str, str] | None = None) -> Response:
        """GET with retries. Returns a 2xx response, or raises NotFound / FetchError.
        `headers` are added to this request; the user agent cannot be replaced."""
        if headers and any(name.lower() == "user-agent" for name in headers):
            raise ValueError("an adapter may not replace the User-Agent (DESIGN 5.5)")
        problem = ""
        wait = 0.0
        for attempt, backoff in enumerate((0.0, *BACKOFF_S), start=1):
            if attempt > 1:
                self._sleep(max(backoff, wait))
            self.limiter.wait()
            wait = 0.0
            try:
                r = self._client.get(url, headers=headers)
            except httpx.TransportError as exc:  # connection errors and timeouts
                problem = f"{type(exc).__name__}: {exc}"
                continue
            if r.is_success:
                return Response(
                    url=url,
                    final_url=str(r.url),
                    status=r.status_code,
                    body=r.content,
                    content_type=r.headers.get("Content-Type"),
                )
            if r.status_code in NOT_FOUND_STATUS:
                raise NotFound(url, r.status_code)
            if r.status_code not in RETRY_STATUS:
                raise FetchError(f"HTTP {r.status_code} for {url}: not retried, may be a block")
            problem = f"HTTP {r.status_code}"
            wait = _retry_after_s(r)
            if wait > MAX_RETRY_AFTER_S:
                raise FetchError(f"{url}: server asks to wait {wait:.0f} s; stopping")
        raise FetchError(f"gave up on {url} after {attempt} attempts; last: {problem}")


def _retry_after_s(r: httpx.Response) -> float:
    """Retry-After in seconds; the HTTP-date form is ignored (the fixed wait applies)."""
    value = r.headers.get("Retry-After", "").strip()
    return float(value) if value.isdigit() else 0.0
