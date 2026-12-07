"""baidu_mirror parser on real list responses (tests/fixtures/baidu_mirror/, see its README).

Expected values come from docs/SOURCES.md and from reading the raw items
(expected.json), not from running the parser.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
import yaml

from fanchive.normalize.dates import SHANGHAI
from fanchive.sources.baidu_mirror import BaiduMirrorConfig, BaiduMirrorSource, parse_list
from fanchive.sources.base import ParseError, RawItem

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "backend" / "tests" / "fixtures" / "baidu_mirror"
UK = "eO3agWmkU93jUJMheEtsCw"
LIST_URL = "https://mbd.baidu.com/webpage?type=newhome&action=dynamic&format=jsonp"
FETCHED = datetime(2026, 12, 6, 9, 3, tzinfo=UTC)
EXPECTED = {
    k: v
    for k, v in json.loads((FIXTURES / "expected.json").read_text("utf-8")).items()
    if k != "_note"
}


def raw(name: str, kind: str = "list", body: bytes | None = None) -> RawItem:
    return RawItem(
        url=LIST_URL,
        kind=kind,
        body=(FIXTURES / name).read_bytes() if body is None else body,
        content_type="application/x-javascript",
        fetched_at=FETCHED,
        raw_path=f"weibo/lina_weibo_baidu/20261206T090300Z/{name}",
    )


def edited(name: str, old: str, new: str) -> bytes:
    text = (FIXTURES / name).read_text("utf-8")
    assert text.count(old) >= 1, old
    return text.replace(old, new, 1).encode("utf-8")


@pytest.fixture
def adapter() -> BaiduMirrorSource:
    cfg = BaiduMirrorConfig(
        type="baidu_mirror",
        key="lina_weibo_baidu",
        role="idol",
        name={"en": "Li Na (Weibo via Baidu)"},
        uk=UK,
        mirrors="weibo",
    )
    return BaiduMirrorSource(cfg)


def test_one_document_per_item_in_feed_order(adapter):
    docs = adapter.parse(raw("list_items.txt"))
    assert [d.external_id for d in docs] == list(EXPECTED)


@pytest.mark.parametrize("feed_id", list(EXPECTED))
def test_item_fields_as_read_from_the_raw_item(adapter, feed_id):
    doc = {d.external_id: d for d in adapter.parse(raw("list_items.txt"))}[feed_id]
    want = EXPECTED[feed_id]
    assert doc.url == want["url"]
    assert doc.published_at == datetime.fromisoformat(want["published_at"])
    assert doc.author_name == want["author_name"]
    assert doc.text == "\n".join(want["text"])
    assert [[m.type, m.url] for m in doc.media] == want["media"]


def test_fields_every_mirror_document_shares(adapter):
    for doc in adapter.parse(raw("list_items.txt")):
        assert doc.platform == "weibo"  # what the post is; the mirror is only the way in
        assert doc.via == "baidu_mirror"
        assert doc.source_key == f"baidu_mirror:{UK}"
        assert doc.origin_id is None  # the items carry no Weibo mid (SOURCES.md)
        assert doc.title is None
        assert doc.engagement == {}
        assert (doc.role, doc.lang, doc.date_precision) == ("idol", "zh", "exact")
        assert doc.raw_path == "weibo/lina_weibo_baidu/20261206T090300Z/list_items.txt"
        assert doc.fetched_at == FETCHED
        assert doc.parser_version == "baidu_mirror:1"


def test_a_cut_post_keeps_its_whole_text(adapter):
    """isCut 1: `title` ends in '...' after about 148 characters; the text must not."""
    item = json.loads((FIXTURES / "list_items.txt").read_text("utf-8")[len("callback(") : -1])
    cut = next(i for i in item["data"]["list"] if i["itemData"].get("isCut") == 1)
    doc = {d.external_id: d for d in adapter.parse(raw("list_items.txt"))}[cut["feed_id"]]
    assert cut["itemData"]["title"].endswith("...")
    assert not doc.text.endswith("...") and len(doc.text) > len(cut["itemData"]["title"])


def test_the_list_cursor_and_has_more():
    first = parse_list(raw("list_items.txt"))
    assert first.has_more is True
    assert first.cursor == {"ctime": "17952390037882"}
    last = parse_list(raw("list_last.txt"))
    assert last.has_more is False  # the last page still carries a cursor: only hasMore says stop
    assert len(last.items) == 3


def test_a_null_cursor_value_is_not_sent_back():
    body = edited("list_last.txt", '"ctime":"15441780208174"', '"ctime":null')
    assert parse_list(raw("list_last.txt", body=body)).cursor == {}


def test_the_last_page_ends_at_the_earliest_item(adapter):
    docs = adapter.parse(raw("list_last.txt"))
    assert min(d.published_at.astimezone(SHANGHAI).date() for d in docs) == date(2018, 12, 7)


@pytest.mark.parametrize(
    "body, match",
    [
        ((FIXTURES / "list_refused.txt").read_bytes(), "bot check"),
        ((FIXTURES / "not_jsonp.html").read_bytes(), "not a callback"),
        (edited("list_last.txt", '"errno":"0"', '"errno":"1"'), "errno '1'"),
        (b"callback({not json})", "not JSON"),
        (b"callback(\xff)", "not UTF-8"),
    ],
    ids=["refused-foe", "html-page", "errno", "bad-json", "bad-utf8"],
)
def test_a_response_without_a_list_stops_the_crawl(adapter, body, match):
    with pytest.raises(ParseError, match=match):
        adapter.parse(raw("list_last.txt", body=body))


def test_an_unknown_item_type_is_refused(adapter):
    body = edited("list_last.txt", '"itemType":"dynamic"', '"itemType":"ad"')
    with pytest.raises(ParseError, match="unknown itemType 'ad'"):
        adapter.parse(raw("list_last.txt", body=body))


@pytest.mark.parametrize(
    "old, new",
    [
        ('"dynamic_ctime":', '"dynamic_ctime_gone":'),
        ('"origin_title":', '"origin_title_gone":'),
        ('"img_origin":', '"img_origin_gone":'),
        ('"feed_id":"', '"feed_id":7,"x":"'),
    ],
    ids=["no-time", "no-text", "no-image-url", "id-not-a-string"],
)
def test_a_missing_or_malformed_field_names_the_item(adapter, old, new):
    body = edited("list_items.txt", old, new)
    with pytest.raises(ParseError, match="item .*: a field is missing or malformed"):
        adapter.parse(raw("list_items.txt", body=body))


def test_home_page_gives_no_documents_and_unknown_kind_is_refused(adapter):
    assert adapter.parse(raw("not_jsonp.html", kind="home")) == []
    with pytest.raises(ParseError, match="unknown kind"):
        adapter.parse(raw("list_last.txt", kind="post"))


def test_config_reads_the_real_pack_entry():
    pack = yaml.safe_load((ROOT / "packs" / "lina.yaml").read_text("utf-8"))
    entry = next(e for e in pack["sources"] if e["type"] == "baidu_mirror")
    cfg = BaiduMirrorConfig.model_validate(entry)
    assert (cfg.uk, cfg.mirrors) == (UK, "weibo")
    with pytest.raises(ValueError, match="weibo"):
        BaiduMirrorConfig.model_validate({**entry, "mirrors": "tieba"})
