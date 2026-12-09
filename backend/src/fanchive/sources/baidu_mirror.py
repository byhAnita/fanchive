"""Baidu homepage mirror of a Weibo account (mbd.baidu.com): JSONP list responses.

The list responses carry the posts themselves, so parse() of a `list` gives
one document per item (DESIGN 5.4). Item facts are in docs/SOURCES.md:
- the whole text is `origin_title`; `title` is a display copy, cut at about
  148 characters (`isCut`), and the only text a video item has;
- `imgSrc` is a list of image objects, the empty string, or a cover URL;
- a video post's `imgSrc` holds covers, so only the video is stored.

iter_raw() (DESIGN 5.4, "Crawling"): the home page, whose visitor token is sent
back as the Hmery-Time cookie and the Tenger-Mhor parameter (ETHICS.md), then
list pages until hasMore is 0. The list call's parameters are the ones a
browser's page gives, copied into the pack: Baidu leaves them out of the page
it sends our own user agent.
"""

from __future__ import annotations

import builtins
import itertools
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, ClassVar, Literal, Self
from urllib.parse import parse_qsl, urlencode, urlsplit

from pydantic import Field, model_validator

from fanchive.models import Document, MediaRef, SourceConfig
from fanchive.sources.base import ParseError, RawItem, Refused, own_config, register

if TYPE_CHECKING:
    from fanchive.fetch.context import CrawlContext

WEBPAGE = "https://mbd.baidu.com/webpage"
CALLBACK = "callback"
TOKEN_COOKIE = "Hmery-Time"
TOKEN_PARAM = "Tenger-Mhor"
RUNTIME_RE = re.compile(r"window\.runtime\s*=\s*")
JSONP_RE = re.compile(r"\s*" + CALLBACK + r"\((.*)\)\s*;?\s*", re.S)
VIDEO_ITEM_TYPES = frozenset({"video", "mainSmallVideo"})
ITEM_TYPES = VIDEO_ITEM_TYPES | {"dynamic"}


class BaiduMirrorConfig(SourceConfig):
    uk: str  # the Baidu homepage id
    mirrors: Literal["weibo"]
    # Copied once from the page a phone browser gets (DESIGN 5.4, SOURCES.md):
    browser_tab_url: str  # runtime.user.tabs[id=main].url
    browser_page_version: str = Field(pattern=r"^[0-9]+$")  # the page's data-version

    @model_validator(mode="after")
    def _tab_url_is_this_account(self) -> Self:
        parts = urlsplit(self.browser_tab_url)
        query = dict(parse_qsl(parts.query))
        if f"{parts.scheme}://{parts.netloc}{parts.path}" != WEBPAGE:
            raise ValueError(f"browser_tab_url must start with {WEBPAGE}?")
        if query.get("uk") != self.uk or query.get("tab") != "main":
            raise ValueError("browser_tab_url must be the main tab of this uk")
        return self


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
        if isinstance(data, dict) and data.get("foe"):
            raise Refused(
                f"{raw.url}: refused, no list in the response (foe: the server may ask"
                " for a bot check, or the run's token has expired)"
            )
        raise ParseError(f"{raw.url}: no list in the response, errno {errno!r}")
    query = data.get("query") or {}
    cursor = {k: str(v) for k, v in query.items() if v is not None}
    return ListPage(items=data["list"], has_more=bool(data.get("hasMore")), cursor=cursor)


@register
class BaiduMirrorSource:
    type: ClassVar[str] = "baidu_mirror"
    platform: ClassVar[str] = "weibo"
    parser_version: ClassVar[str] = "baidu_mirror:1"
    config_model: ClassVar[builtins.type[SourceConfig]] = BaiduMirrorConfig

    def __init__(self, cfg: SourceConfig) -> None:
        self.cfg = own_config(BaiduMirrorConfig, cfg)

    @property
    def source_key(self) -> str:
        return f"baidu_mirror:{self.cfg.uk}"

    def iter_raw(self, ctx: CrawlContext) -> Iterator[RawItem]:
        """The home page, then every list page in feed order (newest first).
        The token is read from the run's own home page, which a resumed run
        replays from disk: so it sends the same URLs and replays them too."""
        home_url = self._home_url()
        home = ctx.get(home_url, kind="home", name="home.html")
        yield home
        token = visitor_token(home)
        headers = {"Referer": home_url, "Cookie": f"{TOKEN_COOKIE}={token}"}
        query = self._list_query(token)
        requested: set[str] = set()
        cursor: dict[str, str] = {}
        for n in itertools.count(1):
            url = f"{WEBPAGE}?{urlencode({**query, **cursor})}"
            if url in requested:  # ctx.get() would replay it from disk, forever
                raise ParseError(f"{url}: the cursor leads back to a page already requested")
            requested.add(url)
            page = ctx.get(url, kind="list", name=f"list_{n}.txt", headers=headers)
            yield page
            listing = parse_list(page)
            if not listing.has_more:
                return
            cursor = listing.cursor

    def _home_url(self) -> str:
        context = json.dumps({"uk": self.cfg.uk})
        return f"{WEBPAGE}?{urlencode({'action': 'home', 'type': 'newhome', 'context': context})}"

    def _list_query(self, token: str) -> dict[str, str]:
        """The browser tab's query, switched to JSONP, with the token (DESIGN 5.4)."""
        query = dict(parse_qsl(urlsplit(self.cfg.browser_tab_url).query))
        query.update(
            {
                "format": "jsonp",
                "otherext": f"h5_{self.cfg.browser_page_version}",
                TOKEN_PARAM: token,
                "sid": "",
                "timeout": "5000",
                "ext": json.dumps(
                    {"uk": self.cfg.uk, "lastcontent_nid": ""}, separators=(",", ":")
                ),
                "callback": CALLBACK,
            }
        )
        return query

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


def visitor_token(home: RawItem) -> str:
    """The token the home page hands every visitor: runtime.staticMap.timestamp,
    the same value as its Hmery-Time cookie (SOURCES.md)."""
    text = home.body.decode("utf-8", errors="replace")
    m = RUNTIME_RE.search(text)
    token = ""
    if m:
        try:
            runtime, _ = json.JSONDecoder().raw_decode(text, m.end())
            token = str(runtime["staticMap"]["timestamp"])
        except (json.JSONDecodeError, KeyError, TypeError):
            pass
    if not token.isdigit():
        raise ParseError(f"{home.url}: no visitor token (runtime.staticMap.timestamp) in the page")
    return token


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
