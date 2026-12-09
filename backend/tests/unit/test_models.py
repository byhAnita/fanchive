from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from fanchive.models import Document, SourceConfig
from fanchive.normalize.dates import shanghai_to_utc

BASE = dict(
    platform="sina_blog",
    source_key="sina_blog:1",
    external_id="x",
    url="https://example.invalid/x",
    role="idol",
    text="",
    lang="zh",
    date_precision="exact",
    raw_path="sina_blog/x.html",
    parser_version="t:1",
)
NOW = datetime(2026, 12, 6, tzinfo=UTC)
PLUS8 = timezone(timedelta(hours=8))


def test_naive_time_is_rejected():
    with pytest.raises(ValidationError, match="timezone"):
        Document(**BASE, published_at=datetime(2007, 3, 16, 20, 50), fetched_at=NOW)


def test_aware_time_is_stored_in_utc():
    china = datetime(2007, 3, 16, 20, 50, tzinfo=PLUS8)
    doc = Document(**BASE, published_at=china, fetched_at=china)
    assert doc.published_at.utcoffset() == timedelta(0)
    assert doc.fetched_at.utcoffset() == timedelta(0)
    assert doc.published_at == datetime(2007, 3, 16, 12, 50, tzinfo=UTC)


def test_shanghai_time_converts_to_utc():
    assert shanghai_to_utc("2007-03-16 20:50:25", "%Y-%m-%d %H:%M:%S") == datetime(
        2007, 3, 16, 12, 50, 25, tzinfo=UTC
    )


def test_misspelled_pack_key_is_an_error():
    with pytest.raises(ValidationError, match="enabeld"):
        SourceConfig(type="t", key="k", role="idol", name={}, enabeld=False)
