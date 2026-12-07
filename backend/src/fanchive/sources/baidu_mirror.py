"""Baidu homepage mirror of a Weibo account (mbd.baidu.com): JSONP list responses.

The list responses carry the posts themselves, so parse() of a `list` gives
one document per item (DESIGN 5.4). Item facts are in docs/SOURCES.md:
- the whole text is `origin_title`; `title` is a display copy, cut at about
  148 characters (`isCut`), and the only text a video item has;
- `imgSrc` is a list of image objects, the empty string, or a cover URL;
- a video post's `imgSrc` holds covers, so only the video is stored.

iter_raw() is not written yet: how to build the list call waits on a decision
(DESIGN 5.4), and the pack entry stays disabled until it is.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Literal

from fanchive.models import Document, MediaRef, SourceConfig
from fanchive.sources.base import ParseError, RawItem, register

if TYPE_CHECKING:
    from fanchive.fetch.context import CrawlContext

CALLBACK = "callback"
JSONP_RE = re.compile(r"\s*" + CALLBACK + r"\((.*)\)\s*;?\s*", re.S)
VIDEO_ITEM_TYPES = frozenset({"video", "mainSmallVideo"})
ITEM_TYPES = VIDEO_ITEM_TYPES | {"dynamic"}


class BaiduMirrorConfig(SourceConfig):
    uk: str  # the Baidu homepage id
    mirrors: Literal["weibo"]


@dataclass(frozen=True)
class ListPage:
    items: list[dict[str, Any]]
    has_more: bool
    cursor: dict[str, str]  # merged into the next request; empty on the last page


def parse_list(raw: RawItem) -> ListPage:
    """The items, hasMore and the cursor of one list response.
    Raises ParseError for anything but a successful JSONP list."""
    try:
        text = raw.body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ParseError(f"{raw.url}: list response is not UTF-8: {exc}") from None
    m = JSONP_RE.fullmatch(text)
    if m is None:
        raise ParseError(f"{raw.url}: not a {CALLBACK}(...) JSONP response: {text[:60]!r}")
    try:
        envelope = json.loads(m.group(1))
    except json.JSONDecodeError as exc:
        raise ParseError(f"{raw.url}: JSONP body is not JSON: {exc}") from None
    errno = envelope.get("errno")
    data = envelope.get("data")
    if errno != "0" or not isinstance(data, dict) or not isinstance(data.get("list"), list):
        foe = (data or {}).get("foe") if isinstance(data, dict) else None
        hint = " (the server asks for a bot check: foe)" if foe else ""
        raise ParseError(f"{raw.url}: no list in the response, errno {errno!r}{hint}")
    query = data.get("query") or {}
    cursor = {k: str(v) for k, v in query.items() if v is not None}
    return ListPage(items=data["list"], has_more=bool(data.get("hasMore")), cursor=cursor)


@register
class BaiduMirrorSource:
    type = "baidu_mirror"
    platform = "weibo"
    parser_version = "baidu_mirror:1"
    config_model = BaiduMirrorConfig

    def __init__(self, cfg: BaiduMirrorConfig) -> None:
        self.cfg = cfg

    @property
    def source_key(self) -> str:
        return f"baidu_mirror:{self.cfg.uk}"

    def iter_raw(self, ctx: CrawlContext) -> Iterator[RawItem]:
        raise NotImplementedError("baidu_mirror crawling waits for a decision (DESIGN 5.4)")

    def parse(self, raw: RawItem) -> list[Document]:
        if raw.kind == "home":
            return []
        if raw.kind != "list":
            raise ParseError(f"{raw.url}: unknown kind {raw.kind!r}")
        return [self._checked_document(raw, item) for item in parse_list(raw).items]

    def _checked_document(self, raw: RawItem, item: dict[str, Any]) -> Document:
        where = f"{raw.url}: item {item.get('feed_id')!r}"
        kind = item.get("itemType")
        if kind not in ITEM_TYPES:
            raise ParseError(f"{where}: unknown itemType {kind!r}")
        try:
            return self._document(raw, item, kind)
        except (KeyError, TypeError, ValueError) as exc:  # ValueError covers pydantic's
            raise ParseError(f"{where}: a field is missing or malformed: {exc!r}") from None

    def _document(self, raw: RawItem, item: dict[str, Any], kind: str) -> Document:
        data = item["itemData"]
        # Video items have only `title`; a dynamic's `title` may be cut, so it must have the other.
        text = data["title"] if kind in VIDEO_ITEM_TYPES else data["origin_title"]
        return Document(
            platform=self.platform,
            source_key=self.source_key,
            external_id=item["feed_id"],
            url=data["url"],
            via=self.type,
            author_name=_display_name(data),
            role=self.cfg.role,
            text=text.strip(),
            lang="zh",
            published_at=datetime.fromtimestamp(int(item["dynamic_ctime"]), UTC),
            date_precision="exact",
            media=_media(kind, data),
            raw_path=raw.raw_path,
            fetched_at=raw.fetched_at,
            parser_version=self.parser_version,
        )


def _display_name(data: dict[str, Any]) -> str | None:
    info = data.get("displaytype_exinfo")
    return json.loads(info).get("display_name") if info else None


def _media(kind: str, data: dict[str, Any]) -> list[MediaRef]:
    """A video post: the video alone (its imgSrc holds covers). Otherwise the images."""
    if kind == "video":
        return [MediaRef(type="video", url=data["src"])]
    if kind == "mainSmallVideo" or data.get("layout") == "video_play":
        return [MediaRef(type="video", url=data["video_src"]["https"])]
    images = data.get("imgSrc")
    if not isinstance(images, list):  # "" on a text-only post
        return []
    return [MediaRef(type="image", url=im["img_origin"]) for im in images]
