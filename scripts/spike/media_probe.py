"""Spike: can a web page show the archived images straight from their hosts?

Yuhan OK'd this probe on 2026-12-08 (DESIGN 9.1, about 18 requests).
Six image URLs from the dev database (3 Sina blog, 3 Baidu mirror), each asked
three ways: with a foreign Referer (what a normal <img> on our site sends),
with no Referer (what referrerpolicy="no-referrer" sends), and over https with
no Referer (what a browser does when it upgrades an http image on an https page).
One request every 3 s, honest user agent, no cookies. Bodies are saved under
data/raw/media_probe/<time>/ so placeholders can be compared by hash.

Run: uv run --no-project python scripts/spike/media_probe.py
"""

import hashlib
import json
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

UA = "fanchive/0.1.0.dev0 (+https://github.com/byhAnita/fanchive)"
OUR_PAGE = "https://github.com/byhAnita/fanchive"
IMAGES = [
    ("blog orignal 2007", "http://s5.sinaimg.cn/orignal/4c6f81f6b2005091f96c4"),
    ("blog bmiddle 2007", "http://s5.sinaimg.cn/bmiddle/4c6f81f6e88f05759a1c4"),
    ("blog album 2007", "http://album.sina.com.cn/pic/4c6f81f602000ov6"),
    (
        "mirror pics 2019",
        "http://pics0.baidu.com/feed/6609c93d70cf3bc7f96d6f80159745a5cc112a8d.jpeg"
        "?token=11b6a4b7bf6030a126f4b32791060b40&s=67F23BC78E5218D49B39B5A303007091",
    ),
    (
        "mirror pics 2026",
        "http://pics5.baidu.com/feed/64380cd7912397dd50aca82a9a1300a5d1a2876f.jpeg"
        "?token=ffb46141da2f340259a1c332840d5aab",
    ),
    ("mirror bdstatic 2018", "http://b.bdstatic.com/cd7f18f0c7c7b9cfcc4c1a3bdb7bf766.jpeg@h_1280"),
]
VARIANTS = [
    ("foreign-referer", False, {"Referer": OUR_PAGE}),
    ("no-referer", False, {}),
    ("https-no-referer", True, {}),
]


def fetch(url, extra):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **extra})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.headers.get("Content-Type"), r.geturl(), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type"), url, e.read()
    except Exception as e:  # noqa: BLE001 - a spike records every failure kind
        return None, type(e).__name__ + ": " + str(e)[:120], url, b""


def main():
    out = Path("data/raw/media_probe") / datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    first = True
    for i, (label, url) in enumerate(IMAGES):
        for name, https, extra in VARIANTS:
            if not first:
                time.sleep(3)
            first = False
            target = "https://" + url[len("http://") :] if https else url
            status, ctype, final, body = fetch(target, extra)
            digest = hashlib.sha256(body).hexdigest()[:12]
            (out / f"{i}-{name}.bin").write_bytes(body)
            row = {
                "image": label,
                "variant": name,
                "status": status,
                "type": ctype,
                "bytes": len(body),
                "sha": digest,
                "final": final if final != target else None,
            }
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
    text = json.dumps(rows, ensure_ascii=False, indent=1)
    (out / "results.json").write_text(text, encoding="utf-8")
    print("saved", out)


if __name__ == "__main__":
    main()
