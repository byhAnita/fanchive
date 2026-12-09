"""Sina blog adapter (blog.sina.com.cn): server-rendered list and post pages.

Page facts this parser relies on are in docs/SOURCES.md ("Sina blog"). Two
image shapes must leave `text` and go to `media`:
- 2007: <img src=".../sg_trans.gif" real_src="http://s5.sinaimg.cn/orignal/...">,
  the src being a lazy-load placeholder;
- 2010: no <img>, only links like <a href="http://s8/middle/...">http://s8/...</a>
  (truncated host, stored as found).
"""

from __future__ import annotations

import builtins
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar

from bs4 import BeautifulSoup, Tag
from bs4.element import NavigableString

from fanchive.fetch.http import NotFound
from fanchive.models import Document, MediaRef, SourceConfig
from fanchive.normalize.dates import shanghai_to_utc
from fanchive.normalize.encoding import decode_html
from fanchive.sources.base import ParseError, RawItem, own_config, register

if TYPE_CHECKING:
    from fanchive.fetch.context import CrawlContext

BASE_URL = "https://blog.sina.com.cn"
POST_URL_RE = re.compile(r"/s/blog_([0-9a-z]+)\.html")
PAGE_COUNT_RE = re.compile(r"\u5171(\d+)\u9875")  # "gong N ye": N pages in all
TIME_RE = re.compile(r"\((\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\)")
# Image links on sinaimg hosts, with or without the domain: http://s8/middle/...
IMAGE_LINK_RE = re.compile(
    r"^https?://s\d+(?:\.sinaimg\.cn)?/(?:orignal|middle|bmiddle|small|mw\d+)/", re.I
)
PLACEHOLDER = "sg_trans.gif"
# The blog's inline smileys, under four prefixes on the saved run (DESIGN 9.2 7a):
# blog.sina.com.cn/images/face/, my.blog.sina.com.cn/images/face/,
# blogimg.sinajs.cn/images/control/face/, simg.sinajs.cn/blog/images/face/.
EMOTICON_RE = re.compile(
    r"^https?://(?:[a-z0-9-]+\.)*(?:sina\.com\.cn|sinajs\.cn)/(?:[^/?#]+/)*images/(?:control/)?face/",
    re.I,
)
HTML_SPACE_RE = re.compile(r"[ \t\r\n\f]+")  # what HTML collapses; not \xa0 or U+3000
BLOCK_TAGS = ["p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr", "blockquote"]
LINE_STRIP = " \t\xa0\u3000"  # U+3000: ideographic (full-width) space


class SinaBlogConfig(SourceConfig):
    uid: str
    blog_host: str


@dataclass(frozen=True)
class ListPage:
    post_ids: list[str]
    page_count: int


def parse_list(raw: RawItem) -> ListPage:
    """Post ids on one article-list page, in page order, and the total page count."""
    soup = BeautifulSoup(decode_html(raw.body, raw.content_type), "lxml")
    ids = []
    for link in soup.select("span.atc_title a[href]"):
        m = POST_URL_RE.search(str(link["href"]))
        if m is None:
            raise ParseError(f"{raw.url}: list entry without a post link: {link['href']!r}")
        ids.append(m.group(1))
    m_pages = PAGE_COUNT_RE.search(soup.get_text())
    if not ids or m_pages is None:
        raise ParseError(f"{raw.url}: no entries or no page count on a list page")
    return ListPage(post_ids=ids, page_count=int(m_pages.group(1)))


@register
class SinaBlogSource:
    type: ClassVar[str] = "sina_blog"
    platform: ClassVar[str] = "sina_blog"
    parser_version: ClassVar[str] = "sina_blog:2"  # 2: emoticons
    config_model: ClassVar[builtins.type[SourceConfig]] = SinaBlogConfig

    def __init__(self, cfg: SourceConfig) -> None:
        self.cfg = own_config(SinaBlogConfig, cfg)

    @property
    def source_key(self) -> str:
        return f"sina_blog:{self.cfg.uid}"

    def iter_raw(self, ctx: CrawlContext) -> Iterator[RawItem]:
        """Every list page, then every post once, in list order (newest first).
        A missing list page stops the crawl (NotFound propagates); a missing
        post is skipped, since a deleted post is normal."""
        first = ctx.get(self._list_url(1), kind="list", name="list_1.html")
        yield first
        listing = parse_list(first)
        post_ids = list(listing.post_ids)
        for page in range(2, listing.page_count + 1):
            item = ctx.get(self._list_url(page), kind="list", name=f"list_{page}.html")
            yield item
            post_ids += parse_list(item).post_ids
        for post_id in dict.fromkeys(post_ids):  # once each, in order
            try:
                post = ctx.get(
                    f"{BASE_URL}/s/blog_{post_id}.html", kind="post", name=f"post_{post_id}.html"
                )
            except NotFound:
                continue
            yield post

    def _list_url(self, page: int) -> str:
        return f"{BASE_URL}/s/articlelist_{self.cfg.uid}_0_{page}.html"

    def parse(self, raw: RawItem) -> list[Document]:
        if raw.kind == "list":
            return []
        if raw.kind != "post":
            raise ParseError(f"{raw.url}: unknown kind {raw.kind!r}")
        return [self._parse_post(raw)]

    def _parse_post(self, raw: RawItem) -> Document:
        m_id = POST_URL_RE.search(raw.url)
        soup = BeautifulSoup(decode_html(raw.body, raw.content_type), "lxml")
        title = soup.select_one("h2.titName")
        time = soup.select_one("span.time")
        body = soup.select_one("#sina_keyword_ad_area2")
        m_time = TIME_RE.search(time.get_text()) if time else None
        if m_id is None or title is None or m_time is None or body is None:
            raise ParseError(f"{raw.url}: post id, title, time or body not found")
        nick = soup.select_one("#ownernick")

        media = _images(body)
        return Document(
            platform=self.platform,
            source_key=self.source_key,
            external_id=m_id.group(1),
            url=raw.url,
            author_name=nick.get_text(strip=True) if nick else None,
            role=self.cfg.role,
            title=title.get_text(strip=True),
            text=_block_text(body),
            lang="zh",
            published_at=shanghai_to_utc(m_time.group(1), "%Y-%m-%d %H:%M:%S"),
            date_precision="exact",
            media=media,
            raw_path=raw.raw_path,
            fetched_at=raw.fetched_at,
            parser_version=self.parser_version,
        )


def _images(body: Tag) -> list[MediaRef]:
    """Both image shapes as media, in page order, smileys typed `emoticon`. Image links
    are removed from the body, because their text is the URL; <img> has no text and
    can stay."""
    urls: list[str] = []
    for el in body.find_all(["img", "a"]):
        if el.name == "img":
            url = str(el.get("real_src") or el.get("src") or "")
            if url and PLACEHOLDER not in url:
                urls.append(url)
        elif IMAGE_LINK_RE.match(str(el.get("href", ""))):
            urls.append(str(el["href"]))
            el.decompose()
    unique = dict.fromkeys(urls)  # keeps order, drops repeats
    return [
        MediaRef(type="emoticon" if EMOTICON_RE.match(url) else "image", url=url) for url in unique
    ]


def _block_text(body: Tag) -> str:
    """Visible text with a line break per <br> and per block element."""
    for s in list(body.find_all(string=True)):
        if type(s) is NavigableString:  # not comments or scripts
            s.replace_with(HTML_SPACE_RE.sub(" ", s))
    for br in body.find_all("br"):
        br.replace_with("\n")
    for block in body.find_all(BLOCK_TAGS):
        block.append("\n")
    lines = [line.strip(LINE_STRIP) for line in body.get_text().split("\n")]
    text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip()
