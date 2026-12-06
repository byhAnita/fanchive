"""Throwaway spike (ROADMAP Phase 0): can the Baidu mirror of the Weibo be paged?

Loads the Baidu homepage once like a visitor, takes the visitor token it hands
out (the Hmery-Time cookie, also runtime.staticMap.timestamp) and sends it back
as the Tenger-Mhor parameter, as the page's own script does. This is the one
exception docs/ETHICS.md allows; stop if the site asks for a captcha, a login
or a computed signature.

Pages through the list endpoint with the cursor in data.query until
data.hasMore is false or MAX_PAGES is reached. Every raw response goes to
data/raw/baidu_mirror/spike/ (git-ignored) before anything is parsed.

Polite by construction: one request at a time, DELAY_S between requests,
stop on any non-200 status or a response that is not the expected JSONP.

    uv run --no-project python scripts/spike/baidu_mirror.py [MAX_PAGES]
"""

from __future__ import annotations

import http.cookiejar
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

UK = "eO3agWmkU93jUJMheEtsCw"
WEBPAGE = "https://mbd.baidu.com/webpage"
HOME_URL = (
    WEBPAGE
    + "?"
    + urllib.parse.urlencode(
        {"action": "home", "type": "newhome", "context": json.dumps({"uk": UK})}
    )
)
DELAY_S = 3.0
USER_AGENT = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)
CALLBACK = "callback"
OUT = Path(__file__).resolve().parents[2] / "data" / "raw" / "baidu_mirror" / "spike"

DATA_VERSION_RE = re.compile(r'data-version="(\d+)"')
JSONP_RE = re.compile(r"^\s*" + CALLBACK + r"\((.*)\)\s*;?\s*$", re.S)

_jar = http.cookiejar.CookieJar()
_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_jar))
_last_request = 0.0


def fetch(url: str, name: str, referer: str | None = None) -> bytes:
    """GET url with the shared cookie jar, save the body to OUT/name."""
    global _last_request
    wait = DELAY_S - (time.monotonic() - _last_request)
    if wait > 0:
        time.sleep(wait)
    headers = {"User-Agent": USER_AGENT}
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers)
    with _opener.open(req, timeout=30) as resp:
        _last_request = time.monotonic()
        if resp.status != 200:
            sys.exit(f"stop: HTTP {resp.status} for {url}")
        body = resp.read()
    (OUT / name).write_bytes(body)
    print(f"GET {url[:110]}... -> {len(body)} B, saved {name}")
    return body


def runtime_of(page: str) -> dict:
    start = page.index("{", page.index("window.runtime"))
    obj, _ = json.JSONDecoder().raw_decode(page[start:])
    return obj


def main() -> None:
    max_pages = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    OUT.mkdir(parents=True, exist_ok=True)

    page = fetch(HOME_URL, "home.html").decode("utf-8")
    runtime = runtime_of(page)
    token = str(runtime["staticMap"]["timestamp"])
    cookie = {c.name: c.value for c in _jar}.get("Hmery-Time")
    print(f"token: staticMap.timestamp={token}, Hmery-Time cookie={cookie}")
    m = DATA_VERSION_RE.search(page)
    page_ver = m.group(1) if m else "undefined"

    tab_url = next(t["url"] for t in runtime["user"]["tabs"] if t["id"] == "main")
    base = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(tab_url).query))
    base.update(
        {
            "format": "jsonp",
            "otherext": f"h5_{page_ver}",
            "Tenger-Mhor": token,
            "sid": "",
            "timeout": "5000",
            "ext": json.dumps({"uk": UK, "lastcontent_nid": ""}, separators=(",", ":")),
            "callback": CALLBACK,
        }
    )

    items: list[dict] = []
    cursor: dict = {}
    for n in range(1, max_pages + 1):
        url = WEBPAGE + "?" + urllib.parse.urlencode({**base, **cursor})
        text = fetch(url, f"list_{n:02d}.txt", referer=HOME_URL).decode("utf-8")
        m = JSONP_RE.match(text)
        if not m:
            sys.exit(f"stop: page {n} is not JSONP ({text[:80]!r})")
        data = json.loads(m.group(1)).get("data") or {}
        batch = data.get("list") or []
        print(
            f"  page {n}: {len(batch)} items, hasMore={data.get('hasMore')!r}, "
            f"query={data.get('query')!r}"
        )
        if n == 1 and batch:
            print("  item keys:", sorted(batch[0].keys()))
        items += batch
        if not batch or not data.get("hasMore") or not data.get("query"):
            break
        cursor = {k: v for k, v in data["query"].items() if v is not None}

    print(f"\ntotal: {len(items)} items over {n} pages")
    if not items:
        return
    shanghai = timezone(timedelta(hours=8))
    dated = sorted((datetime.fromtimestamp(int(it["dynamic_ctime"]), shanghai), it) for it in items)
    print(f"dates: {dated[0][0]:%Y-%m-%d %H:%M} .. {dated[-1][0]:%Y-%m-%d %H:%M} (Asia/Shanghai)")
    by_year = Counter(f"{d:%Y}" for d, _ in dated)
    print("per year:", ", ".join(f"{y}: {c}" for y, c in sorted(by_year.items())))
    print("item types:", dict(Counter(it["itemType"] for _, it in dated)))
    print("oldest 5:")
    for d, it in dated[:5]:
        title = (it.get("itemData") or {}).get("title") or ""
        print(f"  {d:%Y-%m-%d} {it['itemType']} {title[:60]!r}")


if __name__ == "__main__":
    main()
