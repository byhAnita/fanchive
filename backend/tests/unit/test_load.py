"""fanchive load, the part before the database (DESIGN 4.3): which documents a run
gives, what a row holds, and what stops a load before anything is written.
The writing itself is tested against Postgres in tests/integration/."""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from fanchive import cli
from fanchive.crawl import SourceSetupError
from fanchive.db.tables import Base
from fanchive.fetch.http import Response
from fanchive.load import LoadError, document_row, in_range, read_run
from fanchive.models import Document
from fanchive.normalize.text import normalize
from fanchive.packs import DateRange, load_pack
from fanchive.sources.sina_blog import SinaBlogSource

PACK = Path(__file__).resolve().parents[3] / "packs" / "lina.yaml"
T0 = datetime(2026, 12, 6, 10, 0, 0, tzinfo=UTC)


@pytest.fixture
def pack():
    return load_pack(PACK)


def with_range(pack, start: date, end: date):
    return pack.model_copy(update={"range": DateRange(**{"from": start, "to": end})})


def doc_published(at: datetime) -> Document:
    return Document(
        platform="sina_blog",
        source_key="sina_blog:1",
        external_id="1",
        url="https://blog.example/1",
        role="idol",
        text="x",
        lang="zh",
        published_at=at,
        date_precision="exact",
        raw_path="sina_blog/lina_blog/r/post_1.html",
        fetched_at=T0,
        parser_version="sina_blog:1",
    )


def test_a_run_gives_one_document_per_post_and_none_for_lists(pack, blog_runs):
    blog_runs.make(T0)
    parsed = read_run(pack, "lina_blog", blog_runs.store)
    assert sorted(d.external_id for d in parsed.documents) == sorted(blog_runs.posts)
    assert parsed.out_of_range == 0


def test_documents_outside_the_pack_range_are_counted_not_kept(pack, blog_runs):
    blog_runs.make(T0)
    from_2008 = with_range(pack, date(2008, 1, 1), date(2026, 12, 31))
    parsed = read_run(from_2008, "lina_blog", blog_runs.store)
    assert [d.published_at.year for d in parsed.documents] == [2010]
    assert parsed.out_of_range == 1


@pytest.mark.parametrize(
    "published_utc, expected",
    [
        (datetime(2007, 12, 31, 15, 59, tzinfo=UTC), False),  # 23:59 on 12-31 in Shanghai
        (datetime(2007, 12, 31, 16, 0, tzinfo=UTC), True),  # 00:00 on 01-01 in Shanghai
        (datetime(2008, 12, 31, 15, 59, tzinfo=UTC), True),  # last minute of the last day
        (datetime(2008, 12, 31, 16, 0, tzinfo=UTC), False),
    ],
)
def test_range_days_are_read_in_shanghai(published_utc, expected):
    year_2008 = DateRange(**{"from": date(2008, 1, 1), "to": date(2008, 12, 31)})
    assert in_range(doc_published(published_utc), year_2008) is expected


def test_the_same_post_twice_in_one_run_stops_the_load(pack, blog_runs):
    post_id = blog_runs.posts[0]
    run = blog_runs.make(T0, finished=False)
    url = blog_runs.post_url(post_id) + "?again"  # same post id in the URL
    again = Response(url, url, 200, blog_runs.post_body(post_id), "text/html")
    run.save(again, kind="post", name="again.html", fetched_at=T0)
    run.finish({"items": 4}, T0)
    with pytest.raises(LoadError, match="twice in one run"):
        read_run(pack, "lina_blog", blog_runs.store)


def test_a_document_of_another_source_stops_the_load(pack, blog_runs, monkeypatch):
    blog_runs.make(T0)
    original = SinaBlogSource.parse

    def parse_as_other_source(self, raw):
        return [d.model_copy(update={"source_key": "sina_blog:other"}) for d in original(self, raw)]

    monkeypatch.setattr(SinaBlogSource, "parse", parse_as_other_source)
    with pytest.raises(LoadError, match="sina_blog:other"):
        read_run(pack, "lina_blog", blog_runs.store)


@pytest.mark.parametrize(
    "key, message",
    [("tieba_lina", "no adapter for type 'tieba_bar'"), ("lina_official", "disabled")],
)
def test_sources_that_cannot_be_crawled_cannot_be_loaded(
    pack_with_tieba_on, blog_runs, key, message
):
    with pytest.raises(SourceSetupError, match=message):
        read_run(pack_with_tieba_on, key, blog_runs.store)


def test_a_row_has_every_documents_column_but_id(pack, blog_runs):
    # Document (models.py) and the documents table (tables.py) are written apart;
    # a field added to one and not the other fails here, before any database.
    blog_runs.make(T0)
    row = document_row(read_run(pack, "lina_blog", blog_runs.store).documents[0])
    columns = set(Base.metadata.tables["documents"].columns.keys())
    assert set(row) == columns - {"id"}


def test_row_holds_the_search_text_and_its_hash(pack, blog_runs):
    blog_runs.make(T0)
    doc = read_run(pack, "lina_blog", blog_runs.store).documents[0]
    row = document_row(doc)
    assert row["text_norm"] == normalize(doc.text) != doc.text  # case-folded at least
    assert row["content_hash"] == hashlib.sha256(row["text_norm"].encode("utf-8")).hexdigest()
    assert row["media"] == [m.model_dump() for m in doc.media] and row["media"]


# --- fanchive load on the command line, the paths that need no database ---


def load_args(data_dir: Path) -> list[str]:
    return ["load", "--pack", str(PACK), "--source", "lina_blog", "--data-dir", str(data_dir)]


def test_load_without_database_url_writes_nothing(blog_runs, monkeypatch, capsys):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    blog_runs.make(T0)
    assert cli.main(load_args(blog_runs.data_dir)) == cli.EXIT_USAGE
    assert "DATABASE_URL is not set" in capsys.readouterr().err


def test_load_without_a_finished_run_says_so(blog_runs, monkeypatch, capsys):
    # A URL nobody listens on: the run is looked for before any connection.
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@127.0.0.1:1/none_test")
    blog_runs.make(T0, finished=False)
    assert cli.main(load_args(blog_runs.data_dir)) == cli.EXIT_USAGE
    assert "no finished run" in capsys.readouterr().err
