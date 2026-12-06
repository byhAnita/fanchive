"""One crawl run of one pack source (DESIGN 5.5): adapter, raw run folder, context."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime

from fanchive.fetch.context import CrawlContext
from fanchive.fetch.http import Fetcher
from fanchive.fetch.store import RawStore
from fanchive.packs import Pack, UnimplementedSourceConfig
from fanchive.sources.base import Source, source_class

log = logging.getLogger(__name__)


class SourceSetupError(ValueError):
    """The source cannot be crawled or loaded as configured; nothing was done."""


def _utc_now() -> datetime:
    return datetime.now(UTC)


def open_source(pack: Pack, key: str) -> Source:
    """The adapter for pack source `key`, if it is enabled and has one."""
    cfg = pack.source(key)
    if not cfg.enabled:
        raise SourceSetupError(f"source {key!r} is disabled in pack {pack.pack!r}")
    if isinstance(cfg, UnimplementedSourceConfig):
        raise SourceSetupError(f"source {key!r}: no adapter for type {cfg.type!r} yet")
    return source_class(cfg.type)(cfg)


def crawl(
    pack: Pack,
    key: str,
    store: RawStore,
    fetcher: Fetcher,
    *,
    new_run: bool = False,
    now: Callable[[], datetime] = _utc_now,
) -> CrawlContext:
    """Run (or resume) a crawl of pack source `key` to the end and mark it finished.
    FetchError, NotFound on a page the adapter cannot skip, and ParseError
    propagate and leave the run unfinished, ready to resume."""
    source = open_source(pack, key)
    run = store.open_run(source.platform, key, now=now(), new=new_run)
    if len(run):
        log.info("resuming run %s: %d requests already on disk", run.path, len(run))
    else:
        log.info("new run %s", run.path)
    ctx = CrawlContext(run, fetcher, now=now)
    items = sum(1 for _ in source.iter_raw(ctx))
    run.finish({**ctx.counts, "items": items}, now())
    log.info("finished run %s: %d items, %s", run.path, items, ctx.counts)
    return ctx
