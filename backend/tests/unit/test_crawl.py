"""A whole sina_blog crawl against a fake site built from the trimmed fixtures.

The fake list pages name 4 posts (3 on page 1, 1 on page 2). Post h4ku answers
404 (a deleted post must be skipped); h2hl is served the body of another post.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from fanchive.crawl import SourceSetupError, crawl
from fanchive.fetch.http import FetchError, NotFound
from fanchive.fetch.store import RawStore
from fanchive.packs import load_pack
from fanchive.sources.base import source_class

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "sina_blog"
PACK = Path(__file__).resolve().parents[3] / "packs" / "lina.yaml"
T0 = datetime(2026, 12, 6, 10, 0, 0, tzinfo=UTC)
BASE = "https://blog.sina.com.cn/s/"
LISTS = [BASE + "articlelist_1282376182_0_1.html", BASE + "articlelist_1282376182_0_2.html"]
POST_IDS = ["4c6f81f60100hbps", "4c6f81f60100h4ku", "4c6f81f60100h2hl", "4c6f81f6010007zq"]
POSTS = [f"{BASE}blog_{i}.html" for i in POST_IDS]
LIST_TYPE = "text/html; charset=UTF-8"
POST_TYPE = "text/html"  # no charset, as the real post pages (SOURCES.md)


def site(request: httpx.Request) -> httpx.Response:
    url = str(request.url)
    if url in LISTS:
        body = (FIXTURES / f"list_{LISTS.index(url) + 1}.html").read_bytes()
        return httpx.Response(200, content=body, headers={"Content-Type": LIST_TYPE})
    if url == POSTS[1]:
        return httpx.Response(404)
    if url in POSTS:
        fixture = "4c6f81f6010007zq" if url == POSTS[3] else "4c6f81f60100hbps"
        body = (FIXTURES / f"post_{fixture}.html").read_bytes()
        return httpx.Response(200, content=body, headers={"Content-Type": POST_TYPE})
    return httpx.Response(500)  # an unexpected URL fails loudly after retries


class Recorder:
    """The fake site, recording requests; fails every request after `fail_after`."""

    def __init__(self, fail_after: int | None = None) -> None:
        self.urls: list[str] = []
        self.fail_after = fail_after

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.urls.append(str(request.url))
        if self.fail_after is not None and len(self.urls) > self.fail_after:
            raise httpx.ConnectError("network down")
        return site(request)


@pytest.fixture
def pack():
    return load_pack(PACK)


@pytest.fixture
def store(tmp_path):
    return RawStore(tmp_path / "data")


def test_full_crawl_fetches_lists_then_posts_once_and_skips_the_deleted_one(
    pack, store, make_fetcher
):
    site_log = Recorder()
    ctx = crawl(pack, "lina_blog", store, make_fetcher(site_log), now=lambda: T0)

    assert site_log.urls == LISTS + POSTS
    assert ctx.counts == {"fetched": 5, "replayed": 0, "not_found": 1}
    files = sorted(p.name for p in ctx.run.path.iterdir())
    assert files == sorted(
        ["finished.json", "manifest.jsonl", "list_1.html", "list_2.html"]
        + [f"post_{i}.html" for i in POST_IDS if i != "4c6f81f60100h4ku"]
    )
    assert ctx.run.path == store.root / "sina_blog" / "lina_blog" / "20261206T100000Z"
    finished = json.loads((ctx.run.path / "finished.json").read_text(encoding="utf-8"))
    assert finished["counts"]["items"] == 5


def test_crawled_posts_parse_from_the_store(pack, store, make_fetcher):
    ctx = crawl(pack, "lina_blog", store, make_fetcher(Recorder()), now=lambda: T0)
    adapter = source_class("sina_blog")(pack.source("lina_blog"))
    docs = [d for url in POSTS if url != POSTS[1] for d in adapter.parse(ctx.run.lookup(url))]
    assert [d.external_id for d in docs] == [POST_IDS[0], POST_IDS[2], POST_IDS[3]]
    assert all(d.raw_path.startswith("sina_blog/lina_blog/20261206T100000Z/") for d in docs)


def test_stopped_crawl_resumes_without_fetching_anything_twice(pack, store, make_fetcher):
    first = Recorder(fail_after=3)  # lists and the first post, then the network drops
    with pytest.raises(FetchError):
        crawl(pack, "lina_blog", store, make_fetcher(first), now=lambda: T0)
    saved_first = first.urls[:3]
    assert saved_first == LISTS + POSTS[:1]

    second = Recorder()
    later = T0 + timedelta(hours=1)
    ctx = crawl(pack, "lina_blog", store, make_fetcher(second), now=lambda: later)
    assert second.urls == POSTS[1:]  # nothing from the first attempt again
    assert ctx.run.path.name == "20261206T100000Z"  # the same run folder
    assert ctx.counts == {"fetched": 2, "replayed": 3, "not_found": 1}
    assert (ctx.run.path / "finished.json").exists()


def test_after_a_finished_run_the_next_crawl_starts_a_new_one(pack, store, make_fetcher):
    crawl(pack, "lina_blog", store, make_fetcher(Recorder()), now=lambda: T0)
    again = Recorder()
    later = T0 + timedelta(days=1)
    ctx = crawl(pack, "lina_blog", store, make_fetcher(again), now=lambda: later)
    assert ctx.run.path.name == "20261207T100000Z"
    assert again.urls == LISTS + POSTS


def test_missing_list_page_stops_the_crawl(pack, store, make_fetcher):
    def no_second_page(request):
        if str(request.url) == LISTS[1]:
            return httpx.Response(404)
        return site(request)

    with pytest.raises(NotFound):
        crawl(pack, "lina_blog", store, make_fetcher(no_second_page), now=lambda: T0)
    run = store.open_run("sina_blog", "lina_blog", now=T0)  # resumes: still unfinished
    assert not run.finished and len(run) == 2


@pytest.mark.parametrize(
    "key, message",
    [("tieba_lina", "no adapter for type 'tieba_bar'"), ("lina_official", "disabled")],
)
def test_sources_that_cannot_be_crawled_fetch_nothing(
    pack_with_tieba_on, store, make_fetcher, key, message
):
    site_log = Recorder()
    with pytest.raises(SourceSetupError, match=message):
        crawl(pack_with_tieba_on, key, store, make_fetcher(site_log), now=lambda: T0)
    assert site_log.urls == []
    assert not store.root.exists()


def test_a_post_listed_on_two_pages_is_fetched_and_yielded_once(pack, store, make_fetcher):
    # A new post moves older ones down a page mid-crawl: the same id on pages 1 and 2.
    def shifted(request):
        r = site(request)
        if str(request.url) == LISTS[1]:
            body = r.content.replace(POST_IDS[3].encode(), POST_IDS[0].encode())
            return httpx.Response(200, content=body, headers={"Content-Type": LIST_TYPE})
        return r

    ctx = crawl(pack, "lina_blog", store, make_fetcher(shifted), now=lambda: T0)
    assert ctx.counts == {"fetched": 4, "replayed": 0, "not_found": 1}


def test_new_run_leaves_an_unfinished_run_alone(pack, store, make_fetcher):
    with pytest.raises(FetchError):
        crawl(pack, "lina_blog", store, make_fetcher(Recorder(fail_after=1)), now=lambda: T0)
    fresh = Recorder()
    later = T0 + timedelta(hours=1)
    ctx = crawl(pack, "lina_blog", store, make_fetcher(fresh), new_run=True, now=lambda: later)
    assert ctx.run.path.name == "20261206T110000Z"
    assert fresh.urls == LISTS + POSTS
