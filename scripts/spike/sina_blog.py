"""Throwaway spike (ROADMAP Phase 0): can the Sina blog be collected?

Lists every post of blog.sina.com.cn/u/1282376182 from the server-rendered
article list, then fetches the oldest and the newest post. Prints counts, the
date range and the encoding of each response. Raw responses go to
data/raw/sina_blog/spike/ (git-ignored) before anything is parsed.

Polite by construction: one request at a time, DELAY_S between requests,
stop on any non-200 status. Standard library only, so it runs without the
backend environment:

    uv run --no-project python scripts/spike/sina_blog.py
"""

from __future__ import annotations

import html
import re
import sys
import time
import urllib.request
from pathlib import Path

UID = "1282376182"
BASE = "https://blog.sina.com.cn"
LIST_URL = BASE + "/s/articlelist_" + UID + "_0_{page}.html"
DELAY_S = 3.0
USER_AGENT = "Mozilla/5.0 (compatible; fanchive-spike/0.1; +https://github.com/byhAnita/fanchive)"
OUT = Path(__file__).resolve().parents[2] / "data" / "raw" / "sina_blog" / "spike"

ENTRY_RE = re.compile(
    r'<span class="atc_title">\s*<a[^>]*href="//blog\.sina\.com\.cn/s/blog_(?P<id>[0-9a-z]+)\.html"'
    r"[^>]*>(?P<title>.*?)</a>.*?"
    r'<span class="atc_tm SG_txtc">(?P<date>[^<]+)</span>',
    re.S,
)
PAGES_RE = re.compile(r"共(\d+)页")
META_CHARSET_RE = re.compile(rb'<meta[^>]+charset=["\']?([\w-]+)', re.I)
POST_TIME_RE = re.compile(r'<span class="time SG_txtc">\(([^)]+)\)</span>')
BODY_RE = re.compile(
    r'<div id="sina_keyword_ad_area2" class="articalContent[^"]*">(.*?)</div>\s*<!--', re.S
)

_last_request = 0.0


def fetch(url: str, name: str) -> tuple[bytes, str]:
    """GET url, save the body to OUT/name, return (body, Content-Type header)."""
    global _last_request
    wait = DELAY_S - (time.monotonic() - _last_request)
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        _last_request = time.monotonic()
        if resp.status != 200:
            sys.exit(f"stop: HTTP {resp.status} for {url}")
        body = resp.read()
        content_type = resp.headers.get("Content-Type", "")
    (OUT / name).write_bytes(body)
    print(f"GET {url} -> {len(body)} B, {content_type!r}, saved {name}")
    return body, content_type


def describe_encoding(body: bytes, content_type: str) -> str:
    meta = META_CHARSET_RE.search(body)
    try:
        body.decode("utf-8")
        utf8 = "decodes as UTF-8"
    except UnicodeDecodeError as exc:
        utf8 = f"NOT valid UTF-8 ({exc.reason} at byte {exc.start})"
    meta_value = meta.group(1).decode() if meta else None
    return f"header={content_type!r}, meta={meta_value!r}, {utf8}"


def text_of(fragment: str) -> str:
    no_tags = re.sub(r"<br\s*/?>|</p>", "\n", fragment, flags=re.I)
    no_tags = re.sub(r"<[^>]+>", "", no_tags)
    return re.sub(r"[ \t\r\f\v　\xa0]+", " ", html.unescape(no_tags)).strip()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)

    body, ctype = fetch(LIST_URL.format(page=1), "list_1.html")
    print("  encoding:", describe_encoding(body, ctype))
    page_html = body.decode("utf-8")
    m = PAGES_RE.search(page_html)
    n_pages = int(m.group(1)) if m else 1
    entries = ENTRY_RE.findall(page_html)
    for page in range(2, n_pages + 1):
        body, ctype = fetch(LIST_URL.format(page=page), f"list_{page}.html")
        entries += ENTRY_RE.findall(body.decode("utf-8"))

    ids = [e[0] for e in entries]
    dates = sorted(e[2] for e in entries)
    print(f"\nlist: {n_pages} pages, {len(entries)} entries, {len(set(ids))} unique ids")
    print(f"dates: {dates[0]} .. {dates[-1]} (Asia/Shanghai, as displayed)")
    by_year: dict[str, int] = {}
    for d in dates:
        by_year[d[:4]] = by_year.get(d[:4], 0) + 1
    print("per year:", ", ".join(f"{y}: {n}" for y, n in sorted(by_year.items())))

    oldest = min(entries, key=lambda e: e[2])
    newest = max(entries, key=lambda e: e[2])
    for label, (post_id, title, date) in (("oldest", oldest), ("newest", newest)):
        url = f"{BASE}/s/blog_{post_id}.html"
        body, ctype = fetch(url, f"post_{post_id}.html")
        text = body.decode("utf-8", errors="replace")
        t = POST_TIME_RE.search(text)
        b = BODY_RE.search(text)
        print(f"\n{label}: {post_id} {html.unescape(title)!r}, list date {date}")
        print("  encoding:", describe_encoding(body, ctype))
        print("  post page time:", t.group(1) if t else "NOT FOUND")
        if b:
            plain = text_of(b.group(1))
            print(f"  body: {len(plain)} chars, {b.group(1).count('<img')} <img>")
            print("  first 120 chars:", plain[:120].replace("\n", " / "))
        else:
            print("  body: NOT FOUND (selector needs adjusting)")


if __name__ == "__main__":
    main()
