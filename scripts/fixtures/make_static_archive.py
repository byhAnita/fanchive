"""Build web/src/api/fixtures/archive.json: the static-mode fixture for the PWA's
tests (DESIGN 11.2), made by the real export, not by hand.

Synthetic documents only (no crawled data enters the repo). Needs the integration
test database, which it empties first, like the tests do:

    cd backend && TEST_DATABASE_URL=... uv run python ../scripts/fixtures/make_static_archive.py
"""

from __future__ import annotations

import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import insert, text

from fanchive.db.engine import make_engine
from fanchive.db.tables import Base
from fanchive.load import document_row
from fanchive.models import Document, MediaRef
from fanchive.static import archive_bytes, build_archive

OUT = Path(__file__).resolve().parents[2] / "web" / "src" / "api" / "fixtures" / "archive.json"
FETCHED = datetime(2026, 12, 10, tzinfo=UTC)
WORDS = "".join(chr(c) for c in (0x96EA, 0x82B1, 0x98D8, 0x843D))  # four zh characters

SOURCES = [
    ("blog:1", "sina_blog", {"zh": "blog-zh", "en": "Blog"}),
    ("mirror:1", "weibo", {"zh": "weibo-zh", "en": "Weibo"}),
]
# (external_id, source, platform, published_at UTC, lang, media)
DOCS = [
    ("g", "blog:1", "sina_blog", datetime(2007, 6, 1, 4, 0, tzinfo=UTC), "zh", "image"),
    ("a", "blog:1", "sina_blog", datetime(2008, 12, 31, 15, 59, 59, tzinfo=UTC), "zh", None),
    ("b", "mirror:1", "weibo", datetime(2008, 12, 31, 16, 0, tzinfo=UTC), "zh", None),
    ("c", "blog:1", "sina_blog", datetime(2009, 6, 1, 4, 0, tzinfo=UTC), "zh", None),
    ("d", "mirror:1", "weibo", datetime(2009, 6, 1, 4, 0, tzinfo=UTC), "zh", None),
    ("e", "blog:1", "sina_blog", datetime(2009, 7, 1, 4, 0, tzinfo=UTC), "en", None),
    ("f", "mirror:1", "weibo", datetime(2010, 1, 1, 4, 0, tzinfo=UTC), "zh", "video"),
]


def main() -> int:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url.rsplit("/", 1)[-1].endswith("_test"):
        print("set TEST_DATABASE_URL to a database whose name ends in _test", file=sys.stderr)
        return 2
    engine = make_engine(url)
    tables = Base.metadata.tables
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE documents, crawl_runs, aliases, sources"))
        for key, platform, name in SOURCES:
            conn.execute(
                insert(tables["sources"]).values(
                    source_key=key,
                    pack="p",
                    key=key,
                    type="t",
                    platform=platform,
                    role="idol",
                    name=name,
                )
            )
        for ext, source, platform, at, lang, media in DOCS:
            body = f"{WORDS} {ext} " * 3 if lang == "zh" else f"post {ext} in English"
            doc = Document(
                platform=platform,
                source_key=source,
                external_id=ext,
                url=f"https://example.org/{ext}",
                role="idol",
                text=body,
                lang=lang,
                published_at=at,
                date_precision="exact",
                raw_path="r",
                fetched_at=FETCHED,
                parser_version="v",
                title=f"title {ext}" if platform == "sina_blog" else None,
                media=[MediaRef(type=media, url=f"https://example.org/{ext}.m")] if media else [],
            )
            conn.execute(insert(tables["documents"]), [document_row(doc)])
    data = archive_bytes(build_archive(engine, now=FETCHED))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(data + b"\n")
    print(f"{OUT}: {len(data)} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
