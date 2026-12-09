"""CrawlContext: what an adapter's iter_raw() gets (DESIGN 5.1, 5.5)."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from datetime import UTC, datetime

from fanchive.fetch.http import Fetcher, NotFound
from fanchive.fetch.store import RawRun
from fanchive.sources.base import RawItem

log = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class CrawlContext:
    def __init__(
        self, run: RawRun, fetcher: Fetcher, *, now: Callable[[], datetime] = _utc_now
    ) -> None:
        self.run = run
        self.fetcher = fetcher
        self._now = now
        self.counts = {"fetched": 0, "replayed": 0, "not_found": 0}

    def get(
        self, url: str, *, kind: str, name: str, headers: Mapping[str, str] | None = None
    ) -> RawItem:
        """The response for url: from this run's folder if already fetched,
        else fetched (rate-limited, retried, with `headers` added) and saved
        first. Raises NotFound for 404/410, also when replaying one; FetchError
        means stop. A replay is looked up by url alone, so anything that changes
        the response belongs in the url, not only in a header."""
        try:
            stored = self.run.lookup(url)
        except NotFound:
            self.counts["not_found"] += 1
            raise
        if stored is not None:
            self.counts["replayed"] += 1
            return stored
        try:
            response = self.fetcher.get(url, headers=headers)
        except NotFound as exc:
            self.run.save_not_found(exc, kind=kind, fetched_at=self._now())
            self.counts["not_found"] += 1
            log.info("404 %s", url)
            raise
        item = self.run.save(response, kind=kind, name=name, fetched_at=self._now())
        self.counts["fetched"] += 1
        log.info("GET %s -> %s (%d B)", url, name, len(response.body))
        return item
