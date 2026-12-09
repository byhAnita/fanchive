"""Make the Sina blog parser fixtures from the spike's raw pages.

Reads data/raw/sina_blog/spike/ (git-ignored, from scripts/spike/sina_blog.py)
and writes small copies to backend/tests/fixtures/sina_blog/, which are
committed. Each copy keeps the page's original bytes for the parts the parser
reads (charset meta, title, owner nickname, the article or the list) and
drops the rest: sidebars, scripts, comments, other users. Slicing bytes,
not parsing, so the fixture keeps the real markup, broken nesting included.

    uv run --no-project python scripts/fixtures/trim_sina_blog.py
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "data" / "raw" / "sina_blog" / "spike"
DST = ROOT / "backend" / "tests" / "fixtures" / "sina_blog"

HEAD_RE = re.compile(rb"<meta[^>]+charset=[^>]*>\s*<title>.*?</title>", re.S)
NICK_RE = re.compile(rb'<strong id="ownernick">.*?</strong>', re.S)
BODY_END = "<!-- \u6b63\u6587\u7ed3\u675f -->".encode()  # end of the post body
LIST_END = "<!-- \u5217\u8868END -->".encode()  # end of the article list
LIST_CELLS = 3  # list page 1 has 50 entries; 3 are enough to test the loop


def between(body: bytes, start: bytes, end: bytes, name: str) -> bytes:
    """Bytes from the start marker up to and including the end marker."""
    i = body.find(start)
    j = body.find(end, i)
    if i < 0 or j < 0:
        raise SystemExit(f"{name}: marker not found: {start[:40]!r} .. {end[:40]!r}")
    return body[i : j + len(end)]


def must(m: re.Match[bytes] | None, name: str) -> bytes:
    if m is None:
        raise SystemExit(f"{name}: expected element not found")
    return m.group(0)


def page(head: bytes, *parts: bytes) -> bytes:
    note = b"<!-- trimmed by scripts/fixtures/trim_sina_blog.py -->"
    return b"\n".join([b"<html><head>", head, b"</head><body>", note, *parts, b"</body></html>\n"])


def trim_post(name: str) -> bytes:
    body = (SRC / name).read_bytes()
    article = between(body, b'<div id="articlebody"', BODY_END, name)
    return page(
        must(HEAD_RE.search(body), name),
        must(NICK_RE.search(body), name),
        article,
        b"</div>",  # closes articlebody, whose end tag lies after the marker
    )


def trim_list(name: str, keep_cells: int | None) -> bytes:
    body = (SRC / name).read_bytes()
    items = between(body, b'<div class="articleList">', LIST_END, name)
    if keep_cells is not None:
        cells = items.split(b'<div class="articleCell')
        items = b'<div class="articleCell'.join(cells[: keep_cells + 1])
        items += b"\n" + LIST_END
    pager = between(body, b'<div class="SG_page">', b"</div>", name)
    return page(must(HEAD_RE.search(body), name), items, b"</div>", pager)


def main() -> None:
    DST.mkdir(parents=True, exist_ok=True)
    outputs = {
        "post_4c6f81f6010007zq.html": trim_post("post_4c6f81f6010007zq.html"),
        "post_4c6f81f60100hbps.html": trim_post("post_4c6f81f60100hbps.html"),
        "list_1.html": trim_list("list_1.html", LIST_CELLS),
        "list_2.html": trim_list("list_2.html", None),
    }
    for name, data in outputs.items():
        (DST / name).write_bytes(data)
        print(f"{name}: {len(data)} B")


if __name__ == "__main__":
    main()
