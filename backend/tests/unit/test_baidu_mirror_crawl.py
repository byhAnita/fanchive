"""baidu_mirror iter_raw() against a fake Baidu built from the fixtures (DESIGN 5.4, "Crawling").

The fake home page hands out token 1000000001 (fixture home.html) and also sets it
as a cookie, as the real one does; the client must not keep that cookie, so the
adapter has to send it itself, on a fresh run and on a resumed one alike.
List pages are answered by cursor: none -> list_items.txt (hasMore 1, cursor
CURSOR), CURSOR -> list_last.txt (hasMore 0) unless a test says otherwise.
"""

from __future__ import annotations

import itertools
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import httpx
import pytest

from fanchive.crawl import crawl, open_source
from fanchive.fetch.context import CrawlContext
from fanchive.fetch.http import FetchError
from fanchive.fetch.store import RawStore
from fanchive.packs import load_pack
from fanchive.sources.base import ParseError, Refused

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "backend" / "tests" / "fixtures" / "baidu_mirror"
PACK = ROOT / "packs" / "lina.yaml"
KEY = "lina_weibo_baidu"
UK = "eO3agWmkU93jUJMheEtsCw"
TOKEN = "1000000001"
CURSOR = "17952390037882"  # list_items.txt's data.query.ctime
T0 = datetime(2026, 12, 7, 10, 0, 0, tzinfo=UTC)


def query(request: httpx.Request) -> dict[str, str]:
    return dict(parse_qsl(urlsplit(str(request.url)).query, keep_blank_values=True))


class FakeBaidu:
    """Records every request; answers list calls by their cursor."""

    def __init__(self, pages: dict[str | None, str] | None = None, down: bool = False) -> None:
        self.pages = pages or {None: "list_items.txt", CURSOR: "list_last.txt"}
        self.down = down  # every list call with a cursor fails at the network
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        q = query(request)
        if q.get("action") == "home":
            body = (FIXTURES / "home.html").read_bytes()
            cookie = f"Hmery-Time={TOKEN}; path=/; domain=.baidu.com"
            return httpx.Response(200, content=body, headers={"Set-Cookie": cookie})
        if self.down and "ctime" in q:
            raise httpx.ConnectError("network down")
        return httpx.Response(200, content=(FIXTURES / self.pages[q.get("ctime")]).read_bytes())

    def lists(self) -> list[httpx.Request]:
        return [r for r in self.requests if query(r).get("action") == "dynamic"]


@pytest.fixture
def pack():
    return load_pack(PACK)


@pytest.fixture
def store(tmp_path):
    return RawStore(tmp_path / "data")


def expected_list_query(cursor: str | None) -> dict[str, str]:
    """DESIGN 5.4: the browser tab's query (from the pack), switched to JSONP, plus
    the token and the fixed values, plus the previous page's cursor."""
    tab_url = load_pack(PACK).source(KEY).browser_tab_url
    expected = {
        "tab": "main",
        "uk": UK,
        "user_type": "star",
        "params": dict(parse_qsl(urlsplit(tab_url).query))["params"],
        "num": "10",
        "type": "newhome",
        "action": "dynamic",
        "format": "jsonp",
        "homepage_source": "na",
        "firsttab": "main",
        "otherext": "h5_20261028145235",
        "Tenger-Mhor": TOKEN,
        "sid": "",
        "timeout": "5000",
        "ext": json.dumps({"uk": UK, "lastcontent_nid": ""}, separators=(",", ":")),
        "callback": "callback",
    }
    return expected if cursor is None else {**expected, "ctime": cursor}


def test_a_crawl_reads_the_home_page_then_every_list_page(pack, store, make_fetcher):
    site = FakeBaidu()
    ctx = crawl(pack, KEY, store, make_fetcher(site), now=lambda: T0)
    home, first, last = site.requests
    assert query(home) == {"action": "home", "type": "newhome", "context": json.dumps({"uk": UK})}
    assert "Cookie" not in home.headers  # a first visit, like any visitor
    assert [query(r) for r in (first, last)] == [
        expected_list_query(None),
        expected_list_query(CURSOR),
    ]
    assert ctx.counts == {"fetched": 3, "replayed": 0, "not_found": 0}
    (run,) = (store.root / "weibo" / KEY).iterdir()
    assert (run / "finished.json").exists()


def test_list_calls_send_the_token_cookie_and_the_referer(pack, store, make_fetcher):
    site = FakeBaidu()
    crawl(pack, KEY, store, make_fetcher(site), now=lambda: T0)
    home_url = str(site.requests[0].url)
    for r in site.lists():
        assert r.headers["Cookie"] == f"Hmery-Time={TOKEN}"
        assert r.headers["Referer"] == home_url
        assert r.headers["User-Agent"].startswith("fanchive/")


def test_a_finished_run_parses_into_every_item_once(pack, store, make_fetcher):
    crawl(pack, KEY, store, make_fetcher(FakeBaidu()), now=lambda: T0)
    adapter = open_source(pack, KEY)
    run = store.finished_run("weibo", KEY)
    docs = [d for item in run.responses() for d in adapter.parse(item)]
    assert len(docs) == 10 + 3  # list_items.txt, list_last.txt; the home page gives none
    assert len({d.external_id for d in docs}) == 13


def test_a_resumed_run_sends_the_saved_token_and_fetches_only_the_rest(pack, store, make_fetcher):
    first = FakeBaidu(down=True)
    with pytest.raises(FetchError):
        crawl(pack, KEY, store, make_fetcher(first), now=lambda: T0)
    # A new process: a new client, no cookie from the first one.
    second = FakeBaidu()
    later = T0 + timedelta(days=2)
    ctx = crawl(pack, KEY, store, make_fetcher(second), now=lambda: later)
    (only,) = second.requests  # home and page 1 replayed from disk
    assert query(only) == expected_list_query(CURSOR)
    assert only.headers["Cookie"] == f"Hmery-Time={TOKEN}"
    assert ctx.counts == {"fetched": 1, "replayed": 2, "not_found": 0}


def test_a_refused_list_call_stops_with_refused(pack, store, make_fetcher):
    site = FakeBaidu({None: "list_items.txt", CURSOR: "list_refused.txt"})
    with pytest.raises(Refused, match="refused"):
        crawl(pack, KEY, store, make_fetcher(site), now=lambda: T0)
    (run,) = (store.root / "weibo" / KEY).iterdir()
    assert not (run / "finished.json").exists()


def test_a_cursor_that_leads_back_stops_before_looping(pack, store, make_fetcher):
    # Page 2 hands out page 2's own cursor again: the next URL is one already requested.
    # Without the guard, ctx.get() would replay page 2 from disk for ever, so the loop
    # is driven here with a bound: the test fails instead of hanging.
    site = FakeBaidu({None: "list_items.txt", CURSOR: "list_items.txt"})
    run = store.open_run("weibo", KEY, now=T0)
    ctx = CrawlContext(run, make_fetcher(site), now=lambda: T0)
    with pytest.raises(ParseError, match="leads back"):
        for _ in itertools.islice(open_source(pack, KEY).iter_raw(ctx), 10):
            pass
    assert len(site.lists()) == 2
