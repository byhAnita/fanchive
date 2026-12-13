"""Per-client token buckets for /api/search (DESIGN 11.3, 2b-3 details) and
/api/agent/verify (DESIGN 10.1, 3-3 details), one limiter each.

One uvicorn process serves the API, so the buckets live in memory. The client's
address comes from `request.client`, which uvicorn's proxy-header support fills
from Caddy's `X-Forwarded-For` (fanchive serve --forwarded-allow-ips).
"""

from __future__ import annotations

import ipaddress
import math
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass

MAX_BUCKETS = 10_000
IPV6_PREFIX = 64  # one home or phone usually gets a whole /64


class RateLimited(Exception):
    """Over the limit; `retry_after` is whole seconds until one request fits."""

    def __init__(self, retry_after: int, what: str = "searches") -> None:
        super().__init__(f"too many {what} from this address; try again in {retry_after} s")
        self.retry_after = retry_after


def client_key(host: str | None) -> str:
    """The bucket key: an IPv4 address as is, an IPv6 address as its /64.
    Anything else (a test client's name, no address) is its own key."""
    if not host:
        return "unknown"
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return host
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        return str(ipaddress.IPv6Network((address, IPV6_PREFIX), strict=False))
    return str(address)


@dataclass
class _Bucket:
    tokens: float
    updated: float


class TokenBucketLimiter:
    """`burst` requests at once, refilled at `per_minute` per minute. Thread-safe:
    FastAPI runs the sync endpoints in a thread pool."""

    def __init__(
        self,
        per_minute: int,
        burst: int,
        clock: Callable[[], float] = time.monotonic,
        max_buckets: int = MAX_BUCKETS,
        what: str = "searches",
    ) -> None:
        if per_minute <= 0 or burst <= 0:
            raise ValueError("per_minute and burst must be above 0")
        self._rate = per_minute / 60.0  # tokens per second
        self._burst = float(burst)
        self._clock = clock
        self._max = max_buckets
        self._what = what  # named in the 429 message
        self._buckets: OrderedDict[str, _Bucket] = OrderedDict()
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        """Take one token for `key`, or raise RateLimited."""
        with self._lock:
            now = self._clock()
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = _Bucket(tokens=self._burst, updated=now)
                self._buckets[key] = bucket
                while len(self._buckets) > self._max:
                    self._buckets.popitem(last=False)  # least recently used
            else:
                self._buckets.move_to_end(key)
                elapsed = max(0.0, now - bucket.updated)
                bucket.tokens = min(self._burst, bucket.tokens + elapsed * self._rate)
                bucket.updated = now
            if bucket.tokens >= 1.0:
                bucket.tokens -= 1.0
                return
            wait = max(1, math.ceil((1.0 - bucket.tokens) / self._rate))
            raise RateLimited(wait, self._what)

    def __len__(self) -> int:
        return len(self._buckets)
