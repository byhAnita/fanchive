"""The adapter contract (DESIGN 5.1): RawItem, the Source protocol and the registry.

A pack names each source by `type`. The registry maps that name to an adapter
class. Adapters add themselves with @register; source_class() first imports
every module in this package, so a new adapter module needs no list updated
by hand.
"""

from __future__ import annotations

import builtins
import importlib
import pkgutil
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, ClassVar, Protocol

from fanchive.models import Document, SourceConfig

if TYPE_CHECKING:  # fetch/ imports this module; the reverse is for type checkers only
    from fanchive.fetch.context import CrawlContext


@dataclass(frozen=True)
class RawItem:
    """One response as fetched and saved under data/raw/: the input of parse()."""

    url: str
    kind: str  # set by the adapter when fetching, e.g. "list" or "post"
    body: bytes
    content_type: str | None  # the HTTP header as received, charset or not
    fetched_at: datetime
    raw_path: str  # relative to data/raw/


class Source(Protocol):
    type: ClassVar[str]  # name used in packs, e.g. "baidu_mirror"
    platform: ClassVar[str]  # stored on documents, e.g. "weibo"
    parser_version: ClassVar[str]  # bump when parse() output changes
    # builtins.type: inside this class body, plain `type` is the attribute above
    config_model: ClassVar[builtins.type[SourceConfig]]  # validates the pack entry

    def __init__(self, cfg: SourceConfig) -> None: ...

    @property
    def source_key(self) -> str: ...

    def iter_raw(self, ctx: CrawlContext) -> Iterator[RawItem]:
        """Fetch and yield raw responses, every request through ctx.get().
        Restartable from the top: on resume ctx.get() replays from disk."""
        ...

    def parse(self, raw: RawItem) -> list[Document]:
        """Pure: raw response to documents, no network. Pages that only lead to
        other pages (lists) give an empty list."""
        ...


class ParseError(ValueError):
    """A page lacks something the parser needs; the message names the URL."""


class Refused(ParseError):
    """The server answered but refused the request (a bot check, an expired token).
    The refusal is saved in the run, so resuming replays it: only a new run can go on."""


_REGISTRY: dict[str, type[Source]] = {}


def register[S: type[Source]](cls: S) -> S:
    """Class decorator: make an adapter available under its `type` name."""
    if cls.type in _REGISTRY and _REGISTRY[cls.type] is not cls:
        raise ValueError(f"source type {cls.type!r} registered twice")
    _REGISTRY[cls.type] = cls
    return cls


def _import_adapters() -> None:
    package = importlib.import_module("fanchive.sources")
    for module in pkgutil.iter_modules(package.__path__):
        importlib.import_module(f"{package.__name__}.{module.name}")


def source_class(type_name: str) -> type[Source]:
    """The adapter class for a pack's `type`, e.g. source_class("sina_blog")."""
    _import_adapters()
    try:
        return _REGISTRY[type_name]
    except KeyError:
        known = ", ".join(sorted(_REGISTRY))
        raise KeyError(f"unknown source type {type_name!r}; known: {known}") from None


def own_config[C: SourceConfig](model: type[C], cfg: SourceConfig) -> C:
    """`cfg` as the adapter's own config class. The registry finds an adapter by its
    `type` string, which no type checker can follow, so the narrowing is checked here:
    a config validated by another adapter's model fails loudly instead of half-working."""
    if not isinstance(cfg, model):
        raise TypeError(f"expected {model.__name__}, got {type(cfg).__name__}")
    return cfg


def registered_types() -> dict[str, str]:
    """Every registered `type`, mapped to the module that defines it."""
    _import_adapters()
    return {name: cls.__module__ for name, cls in sorted(_REGISTRY.items())}
