"""The API against Postgres, through FastAPI's TestClient (DESIGN 8.4)."""

from __future__ import annotations

import threading
import time
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, text

from fanchive.api.app import create_app
from fanchive.api.settings import ApiSettings
from fanchive.db.tables import Base
from fanchive.load import document_row
from fanchive.models import Document, MediaRef
from fanchive.search.query import SearchQuery
from fanchive.search.service import search

T0 = datetime(2008, 6, 1, 4, 0, tzinfo=UTC)
PWA = "http://localhost:5173"
NAME = {"zh": "\u5389\u5a1c\u7684\u535a\u5ba2", "en": "Li Na's blog"}


@pytest.fixture
def store(db):
    """source(key, role=...) and doc(external_id, body, ...) -> id, stored as `load` would."""

    def source(key, *, role="idol", platform="sina_blog", name=NAME):
        with db.begin() as conn:
            conn.execute(
                insert(Base.metadata.tables["sources"]).values(
                    source_key=key,
                    pack="p",
                    key=key,
                    type="t",
                    platform=platform,
                    role=role,
                    name=name,
                )
            )

    def doc(external_id, body="x", *, source="blog:1", at=T0, **fields):
        document = Document(
            platform=fields.pop("platform", "sina_blog"),
            source_key=source,
            external_id=external_id,
            url=f"https://example.org/{external_id}",
            role=fields.pop("role", "idol"),
            text=body,
            lang=fields.pop("lang", "zh"),
            published_at=at,
            date_precision="exact",
            raw_path="r",
            fetched_at=T0,
            parser_version="v",
            **fields,
        )
        table = Base.metadata.tables["documents"]
        with db.begin() as conn:
            return conn.execute(
                insert(table).returning(table.c.id), [document_row(document)]
            ).scalar_one()

    source.doc = doc
    return source


@pytest.fixture
def client(db):
    return TestClient(create_app(db, ApiSettings(cors_origins=(PWA,))))


def details(response) -> list[tuple[list, str]]:
    return [(d["loc"], d["type"]) for d in response.json()["detail"]]


# --- /api/search ---


def test_search_gives_what_search_gives(db, store, client):
    store("blog:1")
    store("weibo:2", platform="weibo")
    store.doc("a", "\u5389\u5a1c \u5317\u4eac 2008", title="\u5317\u4eac")
    store.doc("b", "\u5389\u5a1c \u5317\u4eac", at=datetime(2010, 5, 1, tzinfo=UTC))
    store.doc("c", "\u5389\u5a1c \u5317\u4eac", source="weibo:2", platform="weibo")
    store.doc("d", "\u5389\u5a1c", at=T0 - timedelta(days=1))
    params = [
        ("all", "\u53b2\u5a1c"),  # traditional, folded like the CLI does
        ("all", "\u5317\u4eac"),
        ("from", "2008"),
        ("to", "2009"),
        ("source", "blog:1"),
        ("source", "weibo:2"),
        ("sort", "oldest"),
    ]
    response = client.get("/api/search", params=params)
    assert response.status_code == 200
    expected = search(
        db,
        SearchQuery.model_validate(
            {
                "all": ["\u53b2\u5a1c", "\u5317\u4eac"],
                "from": 2008,
                "to": 2009,
                "source": ["blog:1", "weibo:2"],
                "sort": "oldest",
            }
        ),
    )
    assert response.json() == expected.model_dump(mode="json")
    assert response.headers["cache-control"] == "public, max-age=60"
    assert {r["url"].rsplit("/", 1)[1] for r in response.json()["results"]} == {"a", "c"}


def test_an_unknown_parameter_is_refused_not_ignored(store, client):
    store("blog:1")
    store.doc("a")
    response = client.get("/api/search", params={"al": "\u5389\u5a1c"})
    assert response.status_code == 422
    assert details(response) == [(["query", "al"], "extra_forbidden")]


def test_an_empty_term_is_422_on_its_field(client):
    response = client.get("/api/search", params={"all": " "})
    assert response.status_code == 422
    assert details(response) == [(["query", "all"], "value_error")]


def test_a_regex_postgres_refuses_is_422_in_the_same_shape(client):
    response = client.get("/api/search", params={"regex": "("})
    assert response.status_code == 422
    assert details(response) == [(["query", "regex"], "bad_regex")]
    assert "parentheses" in response.json()["detail"][0]["msg"]  # Postgres's own message
    assert response.headers["cache-control"] == "no-store"


def test_a_search_over_the_timeout_is_503(db):
    client = TestClient(create_app(db, ApiSettings(search_timeout_ms=200)))
    locked, release = threading.Event(), threading.Event()

    def hold_lock():
        with db.begin() as conn:
            conn.execute(text("LOCK TABLE documents IN ACCESS EXCLUSIVE MODE"))
            locked.set()
            release.wait(10)

    holder = threading.Thread(target=hold_lock)
    holder.start()
    try:
        assert locked.wait(10)
        started = time.monotonic()
        response = client.get("/api/search", params={"all": "abc"})
        elapsed = time.monotonic() - started
    finally:
        release.set()
        holder.join()
    assert response.status_code == 503
    assert elapsed < 1.5  # the configured 200 ms, not the 2 s default
    assert "took too long" in response.json()["detail"]
    assert response.headers["cache-control"] == "no-store"


# --- /api/documents/{id} ---

DOCUMENT_FIELDS = {
    "id", "title", "text", "text_withheld", "published_at", "date_precision", "platform",
    "source_key", "role", "lang", "url", "archive_url", "via", "is_featured", "author_name",
    "media",
}  # fmt: skip


def test_a_document_has_exactly_the_whitelisted_fields(store, client):
    store("blog:1")
    image = MediaRef(type="image", url="https://example.org/1.jpg")
    doc_id = store.doc(
        "a", "\u6b63\u6587", title="\u6807\u9898", media=[image], author_name="\u5389\u5a1c",
        engagement={"likes": 3}, archive_url="https://web.archive.org/x", via="baidu_mirror",
    )  # fmt: skip
    response = client.get(f"/api/documents/{doc_id}")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == DOCUMENT_FIELDS
    assert body["id"] == str(doc_id)
    assert (body["title"], body["text"]) == ("\u6807\u9898", "\u6b63\u6587")
    assert body["text_withheld"] is False
    assert body["media"] == [image.model_dump(mode="json")]
    assert (body["archive_url"], body["via"]) == ("https://web.archive.org/x", "baidu_mirror")
    assert body["published_at"].startswith("2008-06-01T04:00:00")
    assert response.headers["cache-control"] == "public, max-age=60"


def test_an_unknown_document_is_404_and_a_malformed_id_422(client):
    missing = client.get("/api/documents/00000000-0000-0000-0000-000000000000")
    assert missing.status_code == 404
    assert missing.headers["cache-control"] == "no-store"
    malformed = client.get("/api/documents/not-a-uuid")
    assert malformed.status_code == 422
    assert details(malformed) == [(["path", "doc_id"], "uuid_parsing")]


# DESIGN 5.3, written from the rule, one row per role: (role, featured) ->
# (full text shown, author name shown).
PRIVACY = [
    ("idol", False, True, True),
    ("official", False, True, True),
    ("fanclub", False, False, True),
    ("media", False, False, True),
    ("fan", False, False, False),
    ("unknown", False, False, False),
    ("fan", True, True, False),
    ("media", True, True, True),
]


@pytest.mark.parametrize(("role", "featured", "text_shown", "name_shown"), PRIVACY)
def test_privacy_rules(store, client, role, featured, text_shown, name_shown):
    store("blog:1", role=role)
    doc_id = store.doc("a", "\u5168\u6587", role=role, is_featured=featured, author_name="someone")
    body = client.get(f"/api/documents/{doc_id}").json()
    assert body["text"] == ("\u5168\u6587" if text_shown else None)
    assert body["text_withheld"] is (not text_shown)
    assert body["author_name"] == ("someone" if name_shown else None)


# --- /api/sources ---


def test_sources_count_per_shanghai_year(store, client):
    store("blog:1")
    store("empty:2", role="media", name={"zh": "\u7a7a", "en": "empty"})
    # Each first and last date is a different day in UTC than in Shanghai.
    store.doc("e", at=datetime(2008, 3, 31, 16, 30, tzinfo=UTC))  # 2008-04-01 00:30 there
    store.doc("a", at=datetime(2008, 12, 31, 15, 59, 59, tzinfo=UTC))  # 23:59:59 in Shanghai
    store.doc("b", at=datetime(2008, 12, 31, 16, 0, tzinfo=UTC))  # 2009-01-01 00:00 there
    store.doc("c", at=datetime(2009, 7, 1, tzinfo=UTC))
    store.doc("d", at=datetime(2011, 2, 28, 16, 0, tzinfo=UTC))  # 2011-03-01 there
    response = client.get("/api/sources")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=60"
    blog, empty = response.json()
    assert blog == {
        "source_key": "blog:1",
        "name": NAME,
        "platform": "sina_blog",
        "role": "idol",
        "documents": 5,
        "first": "2008-04-01",
        "last": "2011-03-01",
        "years": [
            {"year": 2008, "documents": 2},
            {"year": 2009, "documents": 2},
            {"year": 2011, "documents": 1},
        ],
    }
    assert empty == {
        "source_key": "empty:2",
        "name": {"zh": "\u7a7a", "en": "empty"},
        "platform": "sina_blog",
        "role": "media",
        "documents": 0,
        "first": None,
        "last": None,
        "years": [],
    }


# --- /api/health, CORS, cache headers ---


def test_health_answers_ok_and_is_never_cached(client):
    response = client.get("/api/health")
    assert (response.status_code, response.json()) == (200, {"status": "ok"})
    assert response.headers["cache-control"] == "no-store"


def test_cors_for_the_listed_origin_only(client):
    listed = client.get("/api/sources", headers={"Origin": PWA})
    assert listed.headers["access-control-allow-origin"] == PWA
    other = client.get("/api/sources", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in other.headers


def test_an_error_carries_cors_headers_too(client):
    """Or the PWA cannot read the 422 it shows next to a field."""
    response = client.get("/api/search", params={"regex": "("}, headers={"Origin": PWA})
    assert response.status_code == 422
    assert response.headers["access-control-allow-origin"] == PWA


def test_preflight_allows_get_only(client):
    def preflight(method):
        return client.options(
            "/api/search", headers={"Origin": PWA, "Access-Control-Request-Method": method}
        )

    assert preflight("GET").status_code == 200
    assert preflight("POST").status_code == 400


def test_no_cors_when_no_origin_is_configured(db):
    client = TestClient(create_app(db, ApiSettings()))
    response = client.get("/api/sources", headers={"Origin": PWA})
    assert "access-control-allow-origin" not in response.headers
