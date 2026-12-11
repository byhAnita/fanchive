"""The search rate limit (DESIGN 11.3, 2b-3 details): the bucket, the client key,
the settings, the 429 through the app, the charset header, and `serve`'s proxy flag."""

from __future__ import annotations

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine

from fanchive import cli
from fanchive.api.app import create_app
from fanchive.api.ratelimit import RateLimited, TokenBucketLimiter, client_key
from fanchive.api.settings import ApiSettings, SettingsError, read_settings
from fanchive.export import openapi_document

CLOSED = "postgresql+psycopg://u:p@127.0.0.1:1/nothing_test"


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def refusing_engine() -> Engine:
    def connect() -> psycopg.Connection:
        raise psycopg.OperationalError("connection refused (test)")

    return create_engine("postgresql+psycopg://", creator=connect)


# --- the bucket ---


def test_burst_then_refused():
    limiter = TokenBucketLimiter(per_minute=30, burst=3, clock=Clock())
    for _ in range(3):
        limiter.check("a")
    with pytest.raises(RateLimited):
        limiter.check("a")


def test_refills_at_the_rate_and_says_when():
    clock = Clock()
    limiter = TokenBucketLimiter(per_minute=30, burst=1, clock=clock)  # one token per 2 s
    limiter.check("a")
    with pytest.raises(RateLimited) as caught:
        limiter.check("a")
    assert caught.value.retry_after == 2
    clock.now += 0.5
    with pytest.raises(RateLimited) as caught:
        limiter.check("a")
    assert caught.value.retry_after == 2  # 1.5 s left, rounded up to a whole second
    clock.now += 1.0
    with pytest.raises(RateLimited) as caught:
        limiter.check("a")
    assert caught.value.retry_after == 1  # 0.5 s left
    clock.now += 0.5
    limiter.check("a")


def test_refill_never_exceeds_the_burst():
    clock = Clock()
    limiter = TokenBucketLimiter(per_minute=60, burst=2, clock=clock)
    limiter.check("a")  # the bucket exists from here; refills happen on later calls
    clock.now += 3600
    limiter.check("a")
    limiter.check("a")
    with pytest.raises(RateLimited):
        limiter.check("a")


def test_clients_have_their_own_buckets():
    limiter = TokenBucketLimiter(per_minute=30, burst=1, clock=Clock())
    limiter.check("a")
    limiter.check("b")
    with pytest.raises(RateLimited):
        limiter.check("a")


def test_least_recently_used_bucket_is_dropped():
    limiter = TokenBucketLimiter(per_minute=30, burst=1, clock=Clock(), max_buckets=2)
    limiter.check("a")
    limiter.check("b")
    with pytest.raises(RateLimited):
        limiter.check("a")  # touches a: b is now the oldest
    limiter.check("c")  # drops b
    assert len(limiter) == 2
    limiter.check("b")  # b starts full again
    with pytest.raises(RateLimited):
        limiter.check("c")  # c was kept, still empty


@pytest.mark.parametrize(("per_minute", "burst"), [(0, 1), (1, 0), (-1, 5)])
def test_bucket_refuses_zero(per_minute, burst):
    with pytest.raises(ValueError):
        TokenBucketLimiter(per_minute=per_minute, burst=burst)


# --- the key ---


@pytest.mark.parametrize(
    ("host", "key"),
    [
        ("203.0.113.7", "203.0.113.7"),
        ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
        ("2001:db8:1:2:bbbb::9", "2001:db8:1:2::/64"),  # same /64, same bucket
        ("::ffff:203.0.113.7", "203.0.113.7"),
        ("testclient", "testclient"),
        (None, "unknown"),
    ],
)
def test_client_key(host, key):
    assert client_key(host) == key


def test_other_ipv6_networks_differ():
    assert client_key("2001:db8:1:2::1") != client_key("2001:db8:1:3::1")


# --- settings ---


def test_rate_defaults():
    settings = read_settings({})
    assert (settings.search_rate_per_minute, settings.search_burst) == (30, 30)


def test_rate_from_env():
    settings = read_settings({"SEARCH_RATE_PER_MINUTE": "12", "SEARCH_BURST": "4"})
    assert (settings.search_rate_per_minute, settings.search_burst) == (12, 4)


@pytest.mark.parametrize("name", ["SEARCH_RATE_PER_MINUTE", "SEARCH_BURST"])
@pytest.mark.parametrize("value", ["0", "-3", "ten", "1.5"])
def test_rate_refused(name, value):
    with pytest.raises(SettingsError, match=name):
        read_settings({name: value})


# --- through the app ---


def limited_client(burst: int = 1) -> TestClient:
    settings = ApiSettings(
        cors_origins=("https://byhanita.github.io",), search_rate_per_minute=30, search_burst=burst
    )
    return TestClient(create_app(refusing_engine(), settings))


def test_search_over_the_limit_is_429():
    client = limited_client(burst=2)
    origin = {"Origin": "https://byhanita.github.io"}
    assert client.get("/api/search?all=x", headers=origin).status_code == 503  # reached the db
    assert client.get("/api/search?all=y", headers=origin).status_code == 503
    response = client.get("/api/search?all=z", headers=origin)
    assert response.status_code == 429
    assert response.json() == {
        "detail": "too many searches from this address; try again in 2 s",
        "type": "rate_limited",
    }
    assert response.headers["retry-after"] == "2"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["access-control-allow-origin"] == "https://byhanita.github.io"


def test_only_search_is_limited():
    client = limited_client(burst=1)
    client.get("/api/search?all=x")
    assert client.get("/api/search?all=x").status_code == 429
    for path in ["/api/health", "/api/sources", "/api/documents/" + "0" * 32]:
        assert client.get(path).status_code != 429, path


def test_a_refused_query_still_costs_a_token():
    """Validation runs after the limit: a script sending bad queries is limited too."""
    client = limited_client(burst=1)
    assert client.get("/api/search?page=0").status_code == 422
    assert client.get("/api/search?all=x").status_code == 429


def test_429_is_declared_on_search():
    responses = openapi_document()["paths"]["/api/search"]["get"]["responses"]
    assert responses["429"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/TooManyRequests"
    }


# --- charset ---


@pytest.mark.parametrize("path", ["/api/search?all=x", "/api/health", "/api/search?page=0"])
def test_json_says_utf8(path):
    """Success, 503 and 422 alike; Safari guessed GBK without it (DESIGN 11.3)."""
    response = limited_client(burst=5).get(path)
    assert response.headers["content-type"] == "application/json; charset=utf-8"


def test_openapi_content_key_unchanged():
    """The web types are generated from these keys; the charset is added on the wire only."""
    responses = openapi_document()["paths"]["/api/sources"]["get"]["responses"]
    assert list(responses["200"]["content"]) == ["application/json"]


# --- fanchive serve ---


def test_serve_passes_the_trusted_proxy(monkeypatch):
    calls = []
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, **kw: calls.append(kw))
    monkeypatch.setenv("DATABASE_URL", CLOSED)
    args = ["serve", "--forwarded-allow-ips", "172.30.0.10,fd00:fa::10"]
    assert cli.main(args) == 0
    assert calls == [
        {
            "host": "127.0.0.1",
            "port": 8000,
            "proxy_headers": True,
            "forwarded_allow_ips": "172.30.0.10,fd00:fa::10",
        }
    ]


def test_forwarded_for_is_used_only_from_the_trusted_proxy():
    """uvicorn's middleware, as serve configures it, decides the bucket key."""
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

    app = create_app(refusing_engine(), ApiSettings(search_rate_per_minute=30, search_burst=1))
    trusted = TestClient(ProxyHeadersMiddleware(app, trusted_hosts="testclient"))
    trusted.get("/api/search?all=x", headers={"X-Forwarded-For": "203.0.113.1"})
    other = trusted.get("/api/search?all=x", headers={"X-Forwarded-For": "203.0.113.2"})
    assert other.status_code == 503  # a different client: its own bucket
    same = trusted.get("/api/search?all=x", headers={"X-Forwarded-For": "203.0.113.1"})
    assert same.status_code == 429

    app2 = create_app(refusing_engine(), ApiSettings(search_rate_per_minute=30, search_burst=1))
    untrusted = TestClient(ProxyHeadersMiddleware(app2, trusted_hosts="10.9.9.9"))
    untrusted.get("/api/search?all=x", headers={"X-Forwarded-For": "203.0.113.1"})
    forged = untrusted.get("/api/search?all=x", headers={"X-Forwarded-For": "203.0.113.2"})
    assert forged.status_code == 429  # header ignored: still the same sender


def test_bad_rate_setting_stops_serve(monkeypatch, capsys):
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, **kw: pytest.fail("ran"))
    monkeypatch.setenv("DATABASE_URL", CLOSED)
    monkeypatch.setenv("SEARCH_BURST", "0")
    assert cli.main(["serve"]) == cli.EXIT_USAGE
    assert "SEARCH_BURST" in capsys.readouterr().err
