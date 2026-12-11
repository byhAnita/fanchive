"""`fanchive eval check` and missing_keys() against Postgres (DESIGN 10.1, 3-1)."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy import insert, text

from fanchive import cli
from fanchive.db.tables import Base
from fanchive.evalsets import missing_keys
from fanchive.load import document_row
from fanchive.models import Document

T0 = datetime(2008, 6, 1, 4, 0, tzinfo=UTC)


def add(db, source_key: str, external_id: str) -> None:
    doc = Document(
        platform="sina_blog",
        source_key=source_key,
        external_id=external_id,
        url=f"https://example.org/{external_id}",
        role="idol",
        text="t",
        lang="zh",
        published_at=T0,
        date_precision="exact",
        raw_path="r",
        fetched_at=T0,
        parser_version="v",
    )
    with db.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO sources VALUES (:k, 'p', :k, 't', 'x', 'idol', '{}')"
                " ON CONFLICT DO NOTHING"
            ),
            {"k": source_key},
        )
        conn.execute(insert(Base.metadata.tables["documents"]), [document_row(doc)])


def test_missing_keys_matches_source_and_id_together(db):
    add(db, "sina_blog:1", "a")
    add(db, "baidu_mirror:2", "b")
    keys = ["sina_blog:1/a", "baidu_mirror:2/b", "sina_blog:1/b", "baidu_mirror:2/a", "none:9/a"]
    assert missing_keys(db, keys) == ["baidu_mirror:2/a", "none:9/a", "sina_blog:1/b"]


def write_sets(tmp_path, relevant: str, near: str) -> None:
    """One checked query and two unchecked claims, the second naming `near`."""
    search = {
        "id": "s01",
        "lang": "zh",
        "kind": "exact",
        "query": "q",
        "relevant": [relevant],
        "note": "",
        "checked": True,
    }
    claim = {
        "split": "dev",
        "lang": "zh",
        "claim": "c",
        "label": "supported",
        "gold": ["sina_blog:1/a"],
        "near": [],
        "note": "",
        "checked": False,
    }
    claims = [claim | {"id": "c01"}, claim | {"id": "c02", "near": [near]}]
    (tmp_path / "search.jsonl").write_text(json.dumps(search) + "\n", encoding="utf-8")
    lines = "".join(json.dumps(row) + "\n" for row in claims)
    (tmp_path / "claims.jsonl").write_text(lines, encoding="utf-8")


def test_cli_passes_when_every_key_exists(db, test_url, tmp_path, monkeypatch, capsys):
    add(db, "sina_blog:1", "a")
    add(db, "sina_blog:1", "n")
    write_sets(tmp_path, "sina_blog:1/a", "sina_blog:1/n")
    monkeypatch.setenv("DATABASE_URL", test_url)
    assert cli.main(["eval", "check", "--dir", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "1 queries, 2 claims, 2 posts named, 0 missing, 2 lines not yet checked" in out


def test_cli_fails_and_names_a_missing_key(db, test_url, tmp_path, monkeypatch, capsys):
    add(db, "sina_blog:1", "a")
    add(db, "sina_blog:1", "n")
    write_sets(tmp_path, "sina_blog:1/gone", "sina_blog:1/n")
    monkeypatch.setenv("DATABASE_URL", test_url)
    assert cli.main(["eval", "check", "--dir", str(tmp_path)]) == cli.EXIT_STOPPED
    assert "missing: sina_blog:1/gone" in capsys.readouterr().out


def test_cli_checks_near_posts_too(db, test_url, tmp_path, monkeypatch, capsys):
    add(db, "sina_blog:1", "a")
    write_sets(tmp_path, "sina_blog:1/a", "sina_blog:1/gone")
    monkeypatch.setenv("DATABASE_URL", test_url)
    assert cli.main(["eval", "check", "--dir", str(tmp_path)]) == cli.EXIT_STOPPED
    assert "missing: sina_blog:1/gone" in capsys.readouterr().out
