"""Rate limiter and retry policy (DESIGN 5.5), on a fake transport and a fake clock."""

from __future__ import annotations

import httpx
import pytest

from fanchive.fetch.http import FetchError, NotFound
from fanchive.fetch.limiter import RateLimiter

URL = "https://blog.example/s/page.html"


def scripted(*steps: int | Exception, headers: dict[str, str] | None = None):
    """A handler answering each request with the next step: a status code or an
    exception to raise. Records the requests it saw."""
    seen: list[httpx.Request] = []
    queue = list(steps)

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        step = queue.pop(0)
        if isinstance(step, Exception):
            raise step
        return httpx.Response(step, content=b"body", headers=headers or {})

    return handler, seen


# --- rate limiter ---


def test_limiter_refuses_a_delay_below_the_floor(clock):
    with pytest.raises(ValueError, match="floor"):
        RateLimiter(2.9, clock=clock, sleep=clock.sleep)


@pytest.mark.parametrize("elapsed, expected_sleep", [(0.0, 3.0), (1.0, 2.0), (5.0, None)])
def test_limiter_waits_only_the_rest_of_the_delay(clock, elapsed, expected_sleep):
    limiter = RateLimiter(3.0, clock=clock, sleep=clock.sleep)
    limiter.wait()
    assert clock.sleeps == []  # the first request does not wait
    clock.now += elapsed
    limiter.wait()
    assert clock.sleeps == ([expected_sleep] if expected_sleep else [])


def test_requests_start_at_least_the_delay_apart(clock, make_fetcher):
    starts: list[float] = []

    def handler(request):
        starts.append(clock())
        return httpx.Response(200)

    fetcher = make_fetcher(handler, delay_s=4.0)
    for _ in range(3):
        fetcher.get(URL)
    assert [b - a for a, b in zip(starts, starts[1:], strict=False)] == [4.0, 4.0]


# --- retries ---


def test_server_errors_are_retried_with_the_fixed_waits(clock, make_fetcher):
    handler, seen = scripted(503, 502, 200)
    r = make_fetcher(handler).get(URL)
    assert (r.status, r.body, len(seen)) == (200, b"body", 3)
    assert clock.sleeps == [10.0, 30.0]


def test_connection_errors_are_retried(make_fetcher):
    handler, seen = scripted(httpx.ConnectError("refused"), httpx.ReadTimeout("slow"), 200)
    assert make_fetcher(handler).get(URL).status == 200
    assert len(seen) == 3


def test_retries_give_up_after_four_attempts(clock, make_fetcher):
    handler, seen = scripted(500, 500, 500, 500, 200)
    with pytest.raises(FetchError, match="after 4 attempts; last: HTTP 500"):
        make_fetcher(handler).get(URL)
    assert len(seen) == 4
    assert clock.sleeps == [10.0, 30.0, 90.0]


@pytest.mark.parametrize("status", [404, 410])
def test_gone_pages_raise_not_found_without_retry(make_fetcher, status):
    handler, seen = scripted(status, 200)
    with pytest.raises(NotFound) as exc:
        make_fetcher(handler).get(URL)
    assert (exc.value.status, len(seen)) == (status, 1)


@pytest.mark.parametrize("status", [401, 403, 400])
def test_other_client_errors_stop_at_once(make_fetcher, status):
    handler, seen = scripted(status, 200)
    with pytest.raises(FetchError, match="may be a block"):
        make_fetcher(handler).get(URL)
    assert len(seen) == 1


def test_retry_after_longer_than_the_wait_is_respected(clock, make_fetcher):
    handler, _ = scripted(429, 200, headers={"Retry-After": "60"})
    make_fetcher(handler).get(URL)
    assert clock.sleeps == [60.0]


def test_retry_after_above_the_cap_stops_the_crawl(make_fetcher):
    handler, seen = scripted(429, 200, headers={"Retry-After": "3600"})
    with pytest.raises(FetchError, match="wait 3600 s"):
        make_fetcher(handler).get(URL)
    assert len(seen) == 1


# --- identity and redirects ---


def test_redirect_is_followed_and_both_urls_kept(make_fetcher):
    def handler(request):
        if request.url.scheme == "http":
            return httpx.Response(302, headers={"Location": "https://blog.example/s/page.html"})
        return httpx.Response(200, content=b"ok", headers={"Content-Type": "text/html"})

    r = make_fetcher(handler).get("http://blog.example/s/page.html")
    assert r.url == "http://blog.example/s/page.html"
    assert r.final_url == "https://blog.example/s/page.html"
    assert r.content_type == "text/html"


def test_requests_say_who_we_are(make_fetcher):
    handler, seen = scripted(200)
    make_fetcher(handler).get(URL)
    ua = seen[0].headers["User-Agent"]
    assert ua.startswith("fanchive/") and "github.com/byhAnita/fanchive" in ua


def test_headers_are_added_to_their_own_request_only(make_fetcher):
    handler, seen = scripted(200, 200)
    fetcher = make_fetcher(handler)
    fetcher.get(URL, headers={"Referer": "https://blog.example/"})
    fetcher.get(URL)
    assert seen[0].headers["Referer"] == "https://blog.example/"
    assert "Referer" not in seen[1].headers
    assert seen[0].headers["User-Agent"].startswith("fanchive/")


@pytest.mark.parametrize("name", ["User-Agent", "user-agent"])
def test_an_adapter_cannot_replace_the_user_agent(make_fetcher, name):
    handler, seen = scripted(200)
    with pytest.raises(ValueError, match="User-Agent"):
        make_fetcher(handler).get(URL, headers={name: "Mozilla/5.0"})
    assert seen == []


def test_no_cookie_is_kept_from_a_response(make_fetcher):
    # A resumed run replays earlier responses from disk, where no Set-Cookie applies;
    # a jar would make a fresh run send what a resumed one cannot (DESIGN 5.5).
    handler, seen = scripted(200, 200, headers={"Set-Cookie": "visitor=1; Path=/"})
    fetcher = make_fetcher(handler)
    fetcher.get(URL)
    fetcher.get(URL)
    assert "Cookie" not in seen[1].headers


def test_the_real_network_is_blocked_in_tests():
    # conftest's guard: a client without a fake transport must not get out.
    with httpx.Client() as client, pytest.raises(AssertionError, match="real network"):
        client.get("http://fanchive-test.invalid/")
