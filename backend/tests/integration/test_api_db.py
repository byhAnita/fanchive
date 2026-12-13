"""The API against Postgres, through FastAPI's TestClient (DESIGN 8.4)."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, text

from fanchive import cli, static
from fanchive.api.app import create_app
from fanchive.api.schemas import NEVER_SENT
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
    assert response.json()["type"] == "search_timeout"
    assert response.headers["cache-control"] == "no-store"


# --- /api/documents/{id} ---

DOCUMENT_FIELDS = {
    "id", "title", "text", "text_withheld", "published_at", "date_precision", "platform",
    "source_key", "role", "lang", "url", "archive_url", "via", "is_featured", "author_name",
    "media", "prev_id", "next_id",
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


def test_preflight_allows_get_post_and_the_key_header_only(client):
    """POST and Authorization exist for the fact-check (DESIGN 10.1, 3-3 details); one
    middleware cannot scope them to a route, and the GET routes still refuse a POST."""

    def preflight(method, headers=""):
        h = {"Origin": PWA, "Access-Control-Request-Method": method}
        if headers:
            h["Access-Control-Request-Headers"] = headers
        return client.options("/api/agent/verify", headers=h)

    assert preflight("GET").status_code == 200
    assert preflight("POST", "authorization, content-type").status_code == 200
    assert preflight("POST", "authorization").headers["access-control-max-age"] == "600"
    assert preflight("PUT").status_code == 400
    assert preflight("DELETE").status_code == 400
    assert preflight("POST", "x-other").status_code == 400
    assert client.post("/api/search", headers={"Origin": PWA}).status_code == 405


def test_no_cors_when_no_origin_is_configured(db):
    client = TestClient(create_app(db, ApiSettings()))
    response = client.get("/api/sources", headers={"Origin": PWA})
    assert "access-control-allow-origin" not in response.headers


# --- media counts in search results (DESIGN 9.2 7a) ---


def test_search_results_count_images_and_videos_but_not_emoticons(store, client):
    store("blog:1")
    media = [
        MediaRef(type="image", url="https://example.org/1.jpg"),
        MediaRef(type="emoticon", url="https://example.org/face.gif"),
        MediaRef(type="image", url="https://example.org/2.jpg"),
        MediaRef(type="video", url="https://example.org/v.mp4"),
        MediaRef(type="emoticon", url="https://example.org/face2.gif"),
    ]
    store.doc("mixed", "abc", media=media)
    store.doc("smileys", "abc", media=media[1:2], at=T0 + timedelta(days=1))
    store.doc("none", "abc", at=T0 + timedelta(days=2))
    body = client.get("/api/search", params={"all": "abc", "sort": "oldest"}).json()
    counts = [(r["image_count"], r["video_count"]) for r in body["results"]]
    assert counts == [(2, 1), (0, 0), (0, 0)]


# --- earlier / later: prev_id and next_id (DESIGN 9.2 7a) ---


def walk(client, start_id, direction):
    """Follow prev_id or next_id from start_id to the end; the ids met, in order."""
    seen, current = [], start_id
    while current is not None:
        assert current not in seen, "the chain came back to a document"
        seen.append(current)
        current = client.get(f"/api/documents/{current}").json()[direction]
    return seen


def test_prev_and_next_step_through_every_source_by_time_and_id(store, client):
    store("blog:1")
    store("mirror:1", platform="weibo")
    later = T0 + timedelta(hours=1)
    ids = {
        "first": store.doc("first", at=T0 - timedelta(days=400)),
        "mirror": store.doc("m", source="mirror:1", platform="weibo", at=T0),
        "tie_a": store.doc("tie_a", at=later),
        "tie_b": store.doc("tie_b", at=later),
        "tie_c": store.doc("tie_c", source="mirror:1", platform="weibo", at=later),
        "last": store.doc("last", at=later + timedelta(seconds=1)),
    }
    ties = sorted(str(ids[k]) for k in ("tie_a", "tie_b", "tie_c"))  # equal time: id order
    expected = [str(ids["first"]), str(ids["mirror"]), *ties, str(ids["last"])]

    assert walk(client, expected[0], "next_id") == expected
    assert walk(client, expected[-1], "prev_id") == expected[::-1]
    assert client.get(f"/api/documents/{expected[0]}").json()["prev_id"] is None
    assert client.get(f"/api/documents/{expected[-1]}").json()["next_id"] is None


def test_a_lone_document_has_no_neighbours(store, client):
    store("blog:1")
    doc_id = store.doc("only")
    body = client.get(f"/api/documents/{doc_id}").json()
    assert (body["prev_id"], body["next_id"]) == (None, None)


# --- archive.json for static mode (DESIGN 11.2): the API's own answers, written once ---


def archive_setup(store):
    """Two sources, a withheld fan post, a tie in time, and a post on each side of
    a Shanghai new year that falls on a different UTC day."""
    store("blog:1")
    store("fans:1", role="fan", platform="tieba", name={"zh": "\u5427", "en": "bar"})
    tie = T0 + timedelta(hours=1)
    store.doc("a", "\u5fd8", at=datetime(2008, 12, 31, 15, 59, 59, tzinfo=UTC))  # 2008 there
    store.doc("b", at=datetime(2008, 12, 31, 16, 0, tzinfo=UTC))  # 2009-01-01 00:00 there
    store.doc("c", at=tie)
    store.doc("d", at=tie)
    store.doc("f", "\u5168\u6587", source="fans:1", role="fan", platform="tieba", at=tie)
    store.doc("g", at=T0 - timedelta(days=400), media=[MediaRef(type="image", url="https://i/1")])


def api_pages(client, **params) -> list[dict]:
    rows, page = [], 1
    while True:
        body = client.get("/api/search", params={**params, "page": page, "page_size": 50}).json()
        rows += body["results"]
        if len(rows) >= body["total"]:
            return rows
        page += 1


def keys_anywhere(node) -> set[str]:
    if isinstance(node, dict):
        return set(node) | {k for v in node.values() for k in keys_anywhere(v)}
    if isinstance(node, list):
        return {k for v in node for k in keys_anywhere(v)}
    return set()


def test_archive_equals_the_api_answers(store, client, db, monkeypatch):
    archive_setup(store)
    monkeypatch.setattr(static, "MAX_PAGE_SIZE", 2)  # 6 documents: three pages read
    data = static.build_archive(db).model_dump(mode="json")

    assert data["version"] == 1
    assert data["sources"] == client.get("/api/sources").json()
    oldest = api_pages(client, sort="oldest")
    assert [{k: v for k, v in r.items() if k != "year"} for r in data["rows"]] == oldest
    assert [r["id"] for r in data["documents"]] == [r["id"] for r in oldest]
    for doc in data["documents"]:
        assert doc == client.get(f"/api/documents/{doc['id']}").json()
    newest = [r["id"] for r in api_pages(client, sort="newest")]
    assert [r["id"] for r in reversed(data["rows"])] == newest


def test_archive_years_are_the_search_filter_years(store, client, db):
    archive_setup(store)
    rows = static.build_archive(db).rows
    assert {r.year for r in rows} == {2007, 2008, 2009}
    for year in (2007, 2008, 2009):
        expected = [r["id"] for r in api_pages(client, sort="oldest", **{"from": year, "to": year})]
        assert [str(r.id) for r in rows if r.year == year] == expected


def test_archive_withholds_and_never_sends_what_the_api_does_not(store, db):
    """Text withheld as on /api/documents; snippets are shown for every role (DESIGN 5.3)."""
    archive_setup(store)
    data = static.build_archive(db).model_dump(mode="json")
    fan = [d for d in data["documents"] if d["role"] == "fan"]
    assert len(fan) == 1
    assert (fan[0]["text"], fan[0]["text_withheld"]) == (None, True)
    assert keys_anywhere(data) & NEVER_SENT == set()


def test_archive_refuses_counts_that_disagree(store, db, monkeypatch):
    archive_setup(store)
    real = static.list_sources

    def one_short(engine):
        sources = real(engine)
        sources[0] = sources[0].model_copy(update={"documents": sources[0].documents - 1})
        return sources

    monkeypatch.setattr(static, "list_sources", one_short)
    with pytest.raises(static.ExportError, match="disagree"):
        static.build_archive(db)


def test_export_static_cli_writes_the_file_and_its_hash(store, test_url, tmp_path, monkeypatch):
    archive_setup(store)
    monkeypatch.setenv("DATABASE_URL", test_url)
    out, digest = tmp_path / "a" / "archive.json", tmp_path / "static-data.sha256"
    assert cli.main(["export-static", "--out", str(out), "--sha256-out", str(digest)]) == 0
    raw = out.read_bytes()
    assert digest.read_bytes() == hashlib.sha256(raw).hexdigest().encode() + b"\n"
    assert b"\r" not in raw and b"\n" not in raw  # compact
    assert len(json.loads(raw)["rows"]) == 6
