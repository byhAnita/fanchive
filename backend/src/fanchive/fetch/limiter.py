"""Minimum delay between request starts (DESIGN 5.5).

The clock and sleep are parameters so tests run in no time and can read
exactly how long the crawler would have waited.
"""

from __future__ import annotations

import time
from collections.abc import Callable

# ETHICS.md: never raise crawl rates. A setting may slow the crawl, not speed it up.
MIN_DELAY_FLOOR_S = 3.0


class RateLimiter:
    def __init__(
        self,
        min_delay_s: float = MIN_DELAY_FLOOR_S,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if min_delay_s < MIN_DELAY_FLOOR_S:
            raise ValueError(
                f"crawl delay {min_delay_s} s is below the {MIN_DELAY_FLOOR_S} s floor (ETHICS.md)"
            )
        self.min_delay_s = min_delay_s
        self._clock = clock
        self._sleep = sleep
        self._last_start: float | None = None

    def wait(self) -> None:
        """Block until a request may start, and count it as started."""
        if self._last_start is not None:
            remaining = self.min_delay_s - (self._clock() - self._last_start)
            if remaining > 0:
                self._sleep(remaining)
        self._last_start = self._clock()
