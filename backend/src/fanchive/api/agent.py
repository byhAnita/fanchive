"""What the verify route needs around agent.verify (DESIGN 10.1, 3-3 details): the key
from the Authorization header, the concurrency cap, and the route's own errors."""

from __future__ import annotations

import re
import threading
from collections.abc import Iterator
from contextlib import contextmanager

# Printable ASCII without spaces; a key that is not would also break the header we send.
BEARER = re.compile(r"Bearer ([\x21-\x7e]{8,200})")


class MissingKey(Exception):
    """No usable key in the request. The message never repeats what was sent."""


class AgentUnavailable(Exception):
    """AGENT_ENABLED is off, or the semantic model the retrieval needs is not loaded."""


class AgentBusy(Exception):
    """All agent slots are taken; answered at once instead of holding a worker thread."""


def bearer_key(header: str | None) -> str:
    match = BEARER.fullmatch(header or "")
    if match is None:
        raise MissingKey("send your provider key as 'Authorization: Bearer <key>'")
    return match.group(1)


class Slots:
    """At most `size` agent calls at once. Non-blocking: slow LLM calls must not use up
    the worker threads that search needs (FastAPI runs sync routes in a thread pool)."""

    def __init__(self, size: int) -> None:
        if size <= 0:
            raise ValueError("size must be above 0")
        self._semaphore = threading.BoundedSemaphore(size)

    @contextmanager
    def hold(self) -> Iterator[None]:
        if not self._semaphore.acquire(blocking=False):
            raise AgentBusy("the fact-check is busy; try again in a minute")
        try:
            yield
        finally:
            self._semaphore.release()
