"""Shared test helpers: a fake clock, fetchers on a fake transport, no real network,
and crawl runs built from fixtures."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import pytest
import yaml

from fanchive.fetch.http import Fetcher, Response
from fanchive.fetch.limiter import RateLimiter
from fanchive.fetch.store import RawRun, RawStore
from fanchive.packs import Pack, load_pack

Handler = Callable[[httpx.Request], httpx.Response]
PACK = Path(__file__).resolve().parents[2] / "packs" / "lina.yaml"


@pytest.fixture
def pack_file_with_tieba_on(tmp_path: Path) -> Path:
    """lina.yaml with tieba_lina enabled: an enabled source whose type has no adapter,
    which the real pack no longer holds once every demo source has one."""
    data = yaml.safe_load(PACK.read_text(encoding="utf-8"))
    tieba = next(s for s in data["sources"] if s["key"] == "tieba_lina")
    tieba["enabled"] = True
    path = tmp_path / "packs" / "lina_tieba_on.yaml"
    path.parent.mkdir()
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return path


@pytest.fixture
def pack_with_tieba_on(pack_file_with_tieba_on: Path) -> Pack:
    return load_pack(pack_file_with_tieba_on)


class FakeClock:
    """time.monotonic and time.sleep in one: sleeping moves the clock, and is recorded."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def make_fetcher(clock: FakeClock) -> Callable[..., Fetcher]:
    def make(handler: Handler, delay_s: float = 3.0) -> Fetcher:
        limiter = RateLimiter(delay_s, clock=clock, sleep=clock.sleep)
        return Fetcher(limiter, transport=httpx.MockTransport(handler), sleep=clock.sleep)

    return make


@pytest.fixture(autouse=True)
def _no_real_network(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """CLAUDE.md: never call live platforms in tests. A real httpx transport fails here.
    Only tests marked `live` (deselected by default, run by hand) may reach the network."""
    if request.node.get_closest_marker("live") is not None:
        return

    def refuse(self: httpx.HTTPTransport, request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"test tried the real network: {request.method} {request.url}")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", refuse)


# --- Crawl runs of the Sina blog built from the trimmed fixtures (load tests) ---

BLOG_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "sina_blog"
BLOG_POSTS = ("4c6f81f6010007zq", "4c6f81f60100hbps")  # 2007 and 2010
BLOG_LIST_URL = "https://blog.sina.com.cn/s/articlelist_1282376182_0_1.html"


def blog_post_url(post_id: str) -> str:
    return f"https://blog.sina.com.cn/s/blog_{post_id}.html"


def blog_post_body(post_id: str) -> bytes:
    return (BLOG_FIXTURES / f"post_{post_id}.html").read_bytes()


class BlogRuns:
    """Makes run folders under one data/raw/, as `fanchive crawl` would leave them."""

    posts = BLOG_POSTS
    post_url = staticmethod(blog_post_url)
    post_body = staticmethod(blog_post_body)

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.store = RawStore(data_dir)

    def make(
        self,
        started: datetime,
        posts: dict[str, bytes] | None = None,
        *,
        finished: bool = True,
    ) -> RawRun:
        """A run with list page 1 and the given post bodies (default: both fixtures)."""
        if posts is None:
            posts = {post_id: blog_post_body(post_id) for post_id in BLOG_POSTS}
        run = self.store.open_run("sina_blog", "lina_blog", now=started, new=True)
        listing = (BLOG_FIXTURES / "list_1.html").read_bytes()
        run.save(
            Response(BLOG_LIST_URL, BLOG_LIST_URL, 200, listing, "text/html; charset=UTF-8"),
            kind="list",
            name="list_1.html",
            fetched_at=started,
        )
        for post_id, body in posts.items():
            url = blog_post_url(post_id)
            run.save(
                Response(url, url, 200, body, "text/html"),
                kind="post",
                name=f"post_{post_id}.html",
                fetched_at=started + timedelta(minutes=1),
            )
        if finished:
            counts = {"fetched": 1 + len(posts), "replayed": 0, "not_found": 0}
            run.finish({**counts, "items": 1 + len(posts)}, started + timedelta(minutes=5))
        return run


@pytest.fixture
def blog_runs(tmp_path: Path) -> BlogRuns:
    return BlogRuns(tmp_path / "data")
