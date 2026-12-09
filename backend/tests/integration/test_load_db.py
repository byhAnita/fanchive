"""fanchive load against Postgres (DESIGN 4.3): one transaction, unchanged rows not
written, a changed row rewritten whole, nothing deleted."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text

from fanchive import cli
from fanchive import load as load_module
from fanchive.load import LoadCounts, load
from fanchive.packs import DateRange, Entity, load_pack
from fanchive.sources.sina_blog import SinaBlogSource

PACK = Path(__file__).resolve().parents[3] / "packs" / "lina.yaml"
T1 = datetime(2026, 12, 6, 10, 0, 0, tzinfo=UTC)
T2 = T1 + timedelta(days=1)
OLD_TITLE = "\u5a1c\u5a1c\u642c\u65b0\u5bb6"  # the 2007 post's title, as in expected.json


@pytest.fixture
def pack():
    return load_pack(PACK)


def documents(db) -> dict[str, dict]:
    """Every stored document by external_id, with xmin: the id of the transaction
    that last wrote the row. A row nobody rewrote keeps its xmin."""
    with db.connect() as conn:
        result = conn.execute(text("SELECT *, xmin::text AS xmin FROM documents"))
        return {row["external_id"]: dict(row) for row in result.mappings()}


def scalar(db, sql: str):
    with db.connect() as conn:
        return conn.execute(text(sql)).scalar_one()


def with_new_title(blog_runs) -> dict[str, bytes]:
    old_post, new_post = blog_runs.posts
    body = blog_runs.post_body(old_post)
    assert body.count(OLD_TITLE.encode()) >= 1
    return {
        old_post: body.replace(OLD_TITLE.encode(), (OLD_TITLE + "!").encode()),
        new_post: blog_runs.post_body(new_post),
    }


def test_first_load_stores_every_document_the_source_and_the_run(db, pack, blog_runs):
    run = blog_runs.make(T1)
    counts = load(db, pack, "lina_blog", blog_runs.store, now=lambda: T2)

    assert counts == LoadCounts(inserted=2)
    stored = documents(db)
    assert sorted(stored) == sorted(blog_runs.posts)
    for row in stored.values():
        assert row["raw_path"].startswith(f"sina_blog/lina_blog/{run.id}/")
        assert len(row["text_norm"]) == len(row["text"]) and len(row["content_hash"]) == 64
    with db.connect() as conn:
        source = conn.execute(text("SELECT * FROM sources")).mappings().one()
        recorded = conn.execute(text("SELECT * FROM crawl_runs")).mappings().one()
        aliases = conn.execute(text("SELECT count(*) FROM aliases WHERE pack = 'lina'")).scalar()
    assert dict(source) == {
        "source_key": "sina_blog:1282376182",
        "pack": "lina",
        "key": "lina_blog",
        "type": "sina_blog",
        "platform": "sina_blog",
        "role": "idol",
        "name": {"zh": "\u5389\u5a1c\u7684\u535a\u5ba2", "en": "Li Na's blog"},
    }
    assert recorded["run_id"] == run.id
    assert recorded["raw_dir"] == f"sina_blog/lina_blog/{run.id}"
    assert recorded["started_at"] == T1
    assert recorded["finished_at"] == T1 + timedelta(minutes=5)
    assert recorded["crawl_counts"]["items"] == 3
    assert recorded["loaded_at"] == T2
    assert recorded["load_counts"] == {
        "inserted": 2,
        "updated": 0,
        "unchanged": 0,
        "out_of_range": 0,
    }
    assert aliases == sum(len(names) for e in pack.entities for names in e.aliases.values())


def test_reloading_the_same_run_writes_no_document(db, pack, blog_runs):
    blog_runs.make(T1)
    load(db, pack, "lina_blog", blog_runs.store)
    before = documents(db)

    counts = load(db, pack, "lina_blog", blog_runs.store, now=lambda: T2)

    assert counts == LoadCounts(unchanged=2)
    assert documents(db) == before  # xmin included: no row was rewritten
    assert scalar(db, "SELECT load_counts->>'unchanged' FROM crawl_runs") == "2"
    assert scalar(db, "SELECT loaded_at FROM crawl_runs") == T2


def test_a_changed_post_is_rewritten_in_place_and_the_other_left_alone(db, pack, blog_runs):
    changed, same = blog_runs.posts
    first = blog_runs.make(T1)
    load(db, pack, "lina_blog", blog_runs.store)
    before = documents(db)
    second = blog_runs.make(T2, with_new_title(blog_runs))

    counts = load(db, pack, "lina_blog", blog_runs.store)

    assert counts == LoadCounts(updated=1, unchanged=1)
    after = documents(db)
    assert after[changed]["id"] == before[changed]["id"]
    assert after[changed]["title"] == OLD_TITLE + "!"
    assert after[changed]["raw_path"].startswith(f"sina_blog/lina_blog/{second.id}/")
    assert after[changed]["fetched_at"] == T2 + timedelta(minutes=1)
    assert after[same] == before[same]  # still the first run's raw_path and fetched_at
    assert after[same]["raw_path"].startswith(f"sina_blog/lina_blog/{first.id}/")
    assert scalar(db, "SELECT count(*) FROM crawl_runs") == 2


def test_a_new_parser_version_alone_is_a_change(db, pack, blog_runs, monkeypatch):
    # The comparison covers every column, not only content_hash (DESIGN 4.3).
    blog_runs.make(T1)
    load(db, pack, "lina_blog", blog_runs.store)
    blog_runs.make(T2)
    monkeypatch.setattr(SinaBlogSource, "parser_version", "sina_blog:test")

    counts = load(db, pack, "lina_blog", blog_runs.store)

    assert counts == LoadCounts(updated=2)
    assert {r["parser_version"] for r in documents(db).values()} == {"sina_blog:test"}


def test_a_post_missing_from_a_newer_run_stays(db, pack, blog_runs):
    kept, dropped = blog_runs.posts
    blog_runs.make(T1)
    load(db, pack, "lina_blog", blog_runs.store)
    blog_runs.make(T2, {kept: blog_runs.post_body(kept)})

    counts = load(db, pack, "lina_blog", blog_runs.store)

    assert counts == LoadCounts(unchanged=1)
    assert sorted(documents(db)) == sorted([kept, dropped])


def test_documents_outside_the_range_are_not_stored(db, pack, blog_runs):
    blog_runs.make(T1)
    from_2008 = pack.model_copy(
        update={"range": DateRange(**{"from": date(2008, 1, 1), "to": date(2026, 12, 31)})}
    )
    counts = load(db, from_2008, "lina_blog", blog_runs.store)

    assert counts == LoadCounts(inserted=1, out_of_range=1)
    assert [r["published_at"].year for r in documents(db).values()] == [2010]


def test_aliases_follow_the_pack(db, pack, blog_runs):
    blog_runs.make(T1)
    load(db, pack, "lina_blog", blog_runs.store)
    renamed = pack.model_copy(
        update={"entities": [Entity(id="lina", primary="x", aliases={"en": ["Nana", "Nana"]})]}
    )
    load(db, renamed, "lina_blog", blog_runs.store)

    with db.connect() as conn:
        rows = conn.execute(text("SELECT entity_id, lang, alias FROM aliases")).all()
    assert [tuple(r) for r in rows] == [("lina", "en", "Nana")]


def test_a_failed_load_leaves_the_database_as_it_was(db, pack, blog_runs, monkeypatch):
    blog_runs.make(T1)
    load(db, pack, "lina_blog", blog_runs.store)
    before = documents(db)
    blog_runs.make(T2, with_new_title(blog_runs))
    renamed = pack.model_copy(update={"entities": []})

    def fail(*args, **kwargs):  # the last write of the transaction
        raise RuntimeError("disk full")

    monkeypatch.setattr(load_module, "_record_run", fail)
    with pytest.raises(RuntimeError, match="disk full"):
        load(db, renamed, "lina_blog", blog_runs.store)

    assert documents(db) == before  # the title change was rolled back
    assert scalar(db, "SELECT count(*) FROM aliases") > 0  # so was the alias delete
    assert scalar(db, "SELECT count(*) FROM crawl_runs") == 1


def test_fanchive_load_on_the_command_line(db, blog_runs, test_url, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", test_url)
    blog_runs.make(T1)
    args = ["load", "--pack", str(PACK), "--source", "lina_blog"]

    assert cli.main([*args, "--data-dir", str(blog_runs.data_dir)]) == 0
    assert capsys.readouterr().out.strip() == ("inserted 2, updated 0, unchanged 0, out of range 0")
    assert len(documents(db)) == 2
