"""search() against Postgres (DESIGN 7.2 to 7.4)."""

from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import insert, text

from fanchive import cli
from fanchive.db.tables import Base
from fanchive.load import document_row
from fanchive.models import Document
from fanchive.search.query import SearchQuery
from fanchive.search.service import BadQuery, SearchTimeout, search

T0 = datetime(2008, 6, 1, 4, 0, tzinfo=UTC)
SOURCES = ("sina_blog:1", "baidu_mirror:2")


@pytest.fixture
def docs(db):
    """add(external_id, text, ...) stores one document the way `load` would."""
    with db.begin() as conn:
        for key in SOURCES:
            conn.execute(
                text("INSERT INTO sources VALUES (:k, 'p', :k, 't', 'x', 'idol', '{}')"),
                {"k": key},
            )

    def add(external_id, body, *, title=None, at=T0, source=SOURCES[0], **fields):
        doc = Document(
            platform=fields.pop("platform", "sina_blog"),
            source_key=source,
            external_id=external_id,
            url=f"https://example.org/{external_id}",
            role=fields.pop("role", "idol"),
            title=title,
            text=body,
            lang=fields.pop("lang", "zh"),
            published_at=at,
            date_precision="exact",
            raw_path="r",
            fetched_at=T0,
            parser_version="v",
            **fields,
        )
        with db.begin() as conn:
            conn.execute(insert(Base.metadata.tables["documents"]), [document_row(doc)])

    return add


def found(db, **params) -> list[str]:
    """The external_ids of the results, in result order."""
    page = search(db, SearchQuery.model_validate({"page_size": 50, **params}))
    urls = [r.url for r in page.results]
    return [u.rsplit("/", 1)[1] for u in urls]


def only(db, **params):
    (result,) = search(db, SearchQuery.model_validate(params)).results
    return result


def hits(segments) -> list[str]:
    return [s.text for s in segments if s.hit]


def test_traditional_and_simplified_find_each_other(db, docs):
    docs("simp", "\u5389\u5a1c\u7684\u65b0\u6b4c")
    docs("trad", "\u53b2\u5a1c\u7684\u65b0\u6b4c", at=T0 - timedelta(days=1))
    assert found(db, all=["\u53b2\u5a1c"]) == ["simp", "trad"]
    assert found(db, all=["\u5389\u5a1c"]) == ["simp", "trad"]


def test_percent_and_underscore_are_literal(db, docs):
    docs("pct", "100% sure")
    docs("other", "100 x sure")
    docs("under", "a_b")
    docs("axb", "axb")
    assert found(db, all=["100%"]) == ["pct"]
    assert found(db, all=["a_b"]) == ["under"]


def test_all_any_and_not(db, docs):
    docs("ab", "alpha beta")
    docs("ag", "alpha gamma", at=T0 - timedelta(days=1))
    docs("bg", "beta gamma", at=T0 - timedelta(days=2))
    assert found(db, all=["alpha", "beta"]) == ["ab"]
    assert found(db, any=["beta", "gamma"]) == ["ab", "ag", "bg"]
    assert found(db, all=["gamma"], **{"not": ["alpha"]}) == ["bg"]
    assert found(db, any=["alpha", "beta"], **{"not": ["gamma"]}) == ["ab"]


def test_a_not_term_keeps_untitled_documents(db, docs):
    docs("untitled", "alpha")
    docs("titled", "alpha", title="beta", at=T0 - timedelta(days=1))
    assert found(db, **{"not": ["beta"]}) == ["untitled"]


def test_a_title_only_hit_is_found_and_highlighted(db, docs):
    docs("photos", "", title="\u5fd8")  # a photo post: the title is all there is
    r = only(db, all=["\u5fd8"])
    assert hits(r.title) == ["\u5fd8"]
    assert r.snippet.segments == []


def test_every_occurrence_in_title_and_text_is_highlighted(db, docs):
    docs("x", "\u5389\u5a1c\u5531\u6b4c\uff0c\u5389\u5a1c\u5728\u8df3\u821e", title="\u5389\u5a1c")
    r = only(db, all=["\u5389\u5a1c"], any=["\u8df3\u821e"])
    assert hits(r.title) == ["\u5389\u5a1c"]
    assert hits(r.snippet.segments) == ["\u5389\u5a1c", "\u5389\u5a1c", "\u8df3\u821e"]


def test_regex_is_case_insensitive_and_not_case_folded(db, docs):
    docs("abc", "ABC")
    docs("num", "123", at=T0 - timedelta(days=1))
    assert found(db, regex=r"^\D+$") == ["abc"]  # \d once lower-cased would find only "num"
    assert found(db, regex="^abc$") == ["abc"]
    assert found(db, regex="^ABC$") == ["abc"]  # ~* ignores case; text_norm is folded


def test_regex_highlight_uses_postgres_positions(db, docs):
    docs(
        "x", "\U0001f431\U0001f431 \u6f14\u5531\u4f1a 2008 \u5e74"
    )  # emoji outside the BMP before the hit
    r = only(db, regex=r"\d+")
    assert hits(r.snippet.segments) == ["2008"]
    assert r.title is None


def test_regex_highlight_in_the_title(db, docs):
    docs("x", "\u6b63\u6587", title="2009 \u65b0\u6b4c")
    r = only(db, regex=r"\d{4}")
    assert hits(r.title) == ["2009"]
    assert hits(r.snippet.segments) == []


def test_regex_empty_match_does_not_hit_every_untitled_document(db, docs):
    docs("words", "some text")
    docs("photos", "", title="\u5fd8", at=T0 - timedelta(days=1))
    assert found(db, regex="^$") == ["photos"]  # its empty text, not a missing title


def test_an_invalid_regex_is_a_bad_query_even_when_no_row_is_left(db, docs):
    docs("x", "abc")
    with pytest.raises(BadQuery, match="invalid regular expression"):
        found(db, regex="(")
    with pytest.raises(BadQuery, match="invalid regular expression"):
        found(db, regex="(", **{"from": 1990, "to": 1990})


def test_a_slow_search_is_stopped(db, docs):
    docs("x", "abc")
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
        with pytest.raises(SearchTimeout):
            search(db, SearchQuery(all=["abc"]), timeout_ms=200)
    finally:
        release.set()
        holder.join()


def test_years_are_shanghai_calendar_years(db, docs):
    # 2009-12-31 16:30 UTC is 2010-01-01 00:30 in Shanghai.
    docs("newyear", "x", at=datetime(2009, 12, 31, 16, 30, tzinfo=UTC))
    docs("midnight2010", "x", at=datetime(2009, 12, 31, 16, 0, tzinfo=UTC))  # first instant
    docs("midnight2011", "x", at=datetime(2010, 12, 31, 16, 0, tzinfo=UTC))
    assert found(db, **{"from": 2010, "to": 2010}) == ["newyear", "midnight2010"]
    assert found(db, **{"to": 2009}) == []
    assert found(db, **{"from": 2011}) == ["midnight2011"]


def test_filters(db, docs):
    docs("blog", "x")
    docs("weibo", "x", source=SOURCES[1], platform="weibo", lang="en", role="fan")
    assert found(db, platform=["weibo"]) == ["weibo"]
    assert found(db, source=[SOURCES[0]]) == ["blog"]
    assert found(db, role=["fan", "media"]) == ["weibo"]
    assert found(db, lang=["zh"]) == ["blog"]
    assert found(db, platform=["weibo"], lang=["zh"]) == []


def test_pages_with_equal_dates_never_overlap(db, docs):
    for n in range(5):
        docs(f"d{n}", "same", at=T0)
    pages = [search(db, SearchQuery(page=p, page_size=2)) for p in (1, 2, 3)]
    ids = [r.id for page in pages for r in page.results]
    assert len(ids) == len(set(ids)) == 5
    assert ids == sorted(ids, reverse=True)  # newest first, then id
    assert {page.total for page in pages} == {5}


def test_oldest_first(db, docs):
    docs("new", "x")
    docs("old", "x", at=T0 - timedelta(days=1))
    assert found(db, sort="oldest") == ["old", "new"]
    assert found(db) == ["new", "old"]


def test_a_page_past_the_end_still_reports_the_total(db, docs):
    docs("a", "x")
    docs("b", "x")
    page = search(db, SearchQuery(page=5, page_size=1))
    assert (page.total, page.results) == (2, [])
    assert search(db, SearchQuery(all=["nothing"])).total == 0


# --- fanchive search (DESIGN 7.4) ---


def test_cli_prints_hits_marked(db, docs, test_url, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", test_url)
    docs("x", "line one\nsays hello", title="Hello there")
    assert cli.main(["search", "--all", "HELLO", "--from", "2008"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "1 results, page 1 of 1",
        "2008-06-01 sina_blog <[[Hello]] there>",
        "    line one says [[hello]]",
        "    https://example.org/x",
    ]


@pytest.mark.parametrize(
    "args, message",
    [
        (["--all", "[xin]"], "nothing to search for"),
        (["--from", "2010", "--to", "2009"], "after"),
        (["--regex", "("], "invalid regular expression"),
    ],
)
def test_cli_refuses_a_bad_query_with_exit_2(db, test_url, monkeypatch, capsys, args, message):
    monkeypatch.setenv("DATABASE_URL", test_url)
    assert cli.main(["search", *args]) == 2
    assert message in capsys.readouterr().err
