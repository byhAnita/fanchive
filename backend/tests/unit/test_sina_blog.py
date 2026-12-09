"""sina_blog parser on trimmed real pages (tests/fixtures/sina_blog/, see its README).

Expected values come from docs/SOURCES.md and from reading the pages, not from
running the parser. Post pages are served as "text/html" with no charset
(probed 2026-12-06), so every post test also checks decoding by <meta>.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from fanchive.sources.base import ParseError, RawItem, source_class
from fanchive.sources.sina_blog import SinaBlogConfig, _images, parse_list

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "sina_blog"
OLDEST = "4c6f81f6010007zq"  # 2007, lazy-loaded <img real_src=...>
NEWEST = "4c6f81f60100hbps"  # 2010, images only, as truncated http://sN/... links
FETCHED = datetime(2026, 12, 6, 8, 49, tzinfo=UTC)
# Titles and text as read from the pages, kept in a data file so this source stays ASCII.
EXPECTED = json.loads((FIXTURES / "expected.json").read_text(encoding="utf-8"))


def raw(name: str, kind: str, url: str, content_type: str) -> RawItem:
    return RawItem(
        url=url,
        kind=kind,
        body=(FIXTURES / name).read_bytes(),
        content_type=content_type,
        fetched_at=FETCHED,
        raw_path=f"sina_blog/sina_blog:1282376182/{name}",
    )


def post(post_id: str) -> RawItem:
    url = f"https://blog.sina.com.cn/s/blog_{post_id}.html"
    return raw(f"post_{post_id}.html", "post", url, "text/html")


def list_page(n: int) -> RawItem:
    url = f"https://blog.sina.com.cn/s/articlelist_1282376182_0_{n}.html"
    return raw(f"list_{n}.html", "list", url, "text/html; charset=UTF-8")


@pytest.fixture
def adapter():
    # Through the registry, by the name a pack uses, as the crawler will.
    cfg = SinaBlogConfig(
        type="sina_blog",
        key="lina_blog",
        role="idol",
        name={"en": "Li Na's blog"},
        uid="1282376182",
        blog_host="nana223",
    )
    return source_class("sina_blog")(cfg)


def test_post_identity_and_title(adapter):
    [doc] = adapter.parse(post(OLDEST))
    assert doc.platform == "sina_blog"
    assert doc.source_key == "sina_blog:1282376182"
    assert doc.external_id == OLDEST
    assert doc.url == f"https://blog.sina.com.cn/s/blog_{OLDEST}.html"
    assert doc.title == EXPECTED[OLDEST]["title"]
    assert doc.author_name == EXPECTED[OLDEST]["author_name"]
    assert doc.role == "idol"
    assert doc.fetched_at == FETCHED
    assert doc.parser_version == adapter.parser_version


def test_post_time_is_shanghai_time_stored_as_utc(adapter):
    # The page shows (2007-03-16 20:50:25) in China time: 12:50:25 UTC.
    [doc] = adapter.parse(post(OLDEST))
    assert doc.published_at == datetime(2007, 3, 16, 12, 50, 25, tzinfo=UTC)
    assert doc.published_at.utcoffset() == timedelta(0)
    assert doc.date_precision == "exact"


def test_post_text_one_line_per_paragraph(adapter):
    [doc] = adapter.parse(post(OLDEST))
    assert doc.text.split(chr(10)) == EXPECTED[OLDEST]["text"]


@pytest.mark.parametrize("post_id", [OLDEST, NEWEST])
def test_no_image_url_or_placeholder_left_in_text(adapter, post_id):
    [doc] = adapter.parse(post(post_id))
    for leftover in ("http", "sinaimg", "sg_trans", "&690"):
        assert leftover not in doc.text


def test_lazy_loaded_images_use_real_src(adapter):
    [doc] = adapter.parse(post(OLDEST))
    urls = [m.url for m in doc.media]
    assert urls[-3:] == [
        "http://s5.sinaimg.cn/orignal/4c6f81f6b2005091f96c4",
        "http://s11.sinaimg.cn/orignal/4c6f81f6c2fffc5522eda",
        "http://s12.sinaimg.cn/orignal/4c6f81f603ea83237584b",
    ]
    assert not any("sg_trans.gif" in url for url in urls)
    assert [m.type for m in doc.media] == ["emoticon", "image", "image", "image"]


def test_images_only_post_keeps_title_and_link_images(adapter):
    [doc] = adapter.parse(post(NEWEST))
    assert doc.title == EXPECTED[NEWEST]["title"]
    assert doc.text == ""
    assert doc.published_at == datetime(2010, 3, 8, 9, 28, 33, tzinfo=UTC)
    assert [m.url for m in doc.media] == [
        "http://s8/middle/4c6f81f6t8146b55fc337&690",
        "http://s8/middle/4c6f81f6t8146c10364f7&690",
        "http://s14/middle/4c6f81f6t7353e061799d&690",
        "http://s12/middle/4c6f81f6t8146c617b3db&690",
    ]


TITLE = '<h2 class="titName">t</h2>'
TIME = '<span class="time">(2008-01-02 03:04:05)</span>'


def synthetic(*parts: str) -> RawItem:
    """A minimal post page, for shapes the two fixture posts do not contain."""
    body = ('<meta charset="utf-8">' + "".join(parts)).encode()
    return RawItem(**{**post(OLDEST).__dict__, "body": body})


def article(html: str) -> str:
    return f'<div id="sina_keyword_ad_area2">{html}</div>'


def test_plain_images_kept_and_bare_placeholders_dropped(adapter):
    # Not seen in the two fixture posts; the other 49 posts are unchecked (SOURCES.md).
    # A non-lazy <img src=...> is an image; a placeholder with no real_src is not.
    body = article(
        "<p>body text"
        '<img src="http://s3.sinaimg.cn/orignal/plain1">'
        '<img src="//simg.sinajs.cn/blog7style/images/common/sg_trans.gif" class="SG_icon">'
        "</p>"
    )
    [doc] = adapter.parse(synthetic(TITLE, TIME, body))
    assert [m.url for m in doc.media] == ["http://s3.sinaimg.cn/orignal/plain1"]
    assert doc.text == "body text"


def test_br_breaks_a_line_inside_a_paragraph(adapter):
    body = article("<p>line one<br>line two<br/>  line three</p>")
    [doc] = adapter.parse(synthetic(TITLE, TIME, body))
    assert doc.text.splitlines() == ["line one", "line two", "line three"]


@pytest.mark.parametrize("n", [1, 2])
def test_list_page_gives_no_documents(adapter, n):
    assert adapter.parse(list_page(n)) == []


def test_list_pages_give_post_ids_in_order_and_page_count():
    first = parse_list(list_page(1))  # cut to its first 3 entries
    assert first.post_ids == ["4c6f81f60100hbps", "4c6f81f60100h4ku", "4c6f81f60100h2hl"]
    assert first.page_count == 2
    last = parse_list(list_page(2))
    assert last.post_ids == [OLDEST]
    assert last.page_count == 2


def test_list_page_parsed_as_post_is_an_error_not_an_empty_post(adapter):
    page = list_page(2)
    as_post = RawItem(**{**page.__dict__, "kind": "post", "url": post(OLDEST).url})
    with pytest.raises(ParseError, match=OLDEST):
        adapter.parse(as_post)


@pytest.mark.parametrize(
    "parts",
    [(TIME, article("x")), (TITLE, article("x")), (TITLE, TIME)],
    ids=["no title", "no time", "no body"],
)
def test_post_missing_a_required_part_is_an_error(adapter, parts):
    with pytest.raises(ParseError, match=OLDEST):
        adapter.parse(synthetic(*parts))


# The four smiley prefixes measured on the saved run, and lookalikes that are photos
# (DESIGN 9.2 7a, SOURCES.md).
@pytest.mark.parametrize(
    ("url", "media_type"),
    [
        ("http://blog.sina.com.cn/images/face/004.gif", "emoticon"),
        ("http://my.blog.sina.com.cn/images/face/019.gif", "emoticon"),
        ("http://blogimg.sinajs.cn/images/control/face/12.gif", "emoticon"),
        ("http://simg.sinajs.cn/blog/images/face/031.gif", "emoticon"),
        ("http://s5.sinaimg.cn/orignal/4c6f81f6b2005091f96c4", "image"),
        ("http://album.sina.com.cn/pic/4c6f81f6020007c3", "image"),
        ("http://notsina.com.cn/images/face/004.gif", "image"),
        ("http://example.org/images/face/004.gif", "image"),
        ("http://blog.sina.com.cn/photos/face/004.gif", "image"),
    ],
)
def test_smileys_are_emoticons_and_photos_are_images(url, media_type):
    body = BeautifulSoup(f'<div><img src="{url}"></div>', "lxml").div
    assert [(m.url, m.type) for m in _images(body)] == [(url, media_type)]
