"""Make the Baidu mirror parser fixtures from the spike's raw responses.

Reads data/raw/baidu_mirror/spike/ (git-ignored, from scripts/spike/baidu_mirror.py
and the 2026-12-07 probe) and writes backend/tests/fixtures/baidu_mirror/, which
is committed:

- list_items.txt: page 1's envelope with its list replaced by the items below,
  one per case the parser handles, in feed order. Re-serialized compactly like
  the original; the items themselves are unchanged.
- list_last.txt, list_refused.txt, not_jsonp.html: copied byte for byte (the
  last page, hasMore 0; a refused call, foe; Baidu's HTML "lost" page).
- home.html: the home page our own user agent got on 2026-12-07, with the
  visitor token and the foe_id replaced by fake values (FAKE below): the token
  expires anyway, and a test should not depend on a real one.

    uv run --no-project python scripts/fixtures/trim_baidu_mirror.py
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "data" / "raw" / "baidu_mirror" / "spike"
DST = ROOT / "backend" / "tests" / "fixtures" / "baidu_mirror"
JSONP_RE = re.compile(r"\s*callback\((.*)\)\s*;?\s*", re.S)
PAGES = 28
HOME = "probe_fanchive_ua_home.html"
FAKE = {  # real value -> fake value, each must occur exactly once in HOME
    b'"timestamp":1543256441': b'"timestamp":1000000001',
    b'"foe_id":"10482228559219067848"': b'"foe_id":"10000000000000000001"',
}

# feed_id -> the case it covers (README.md in the fixture folder says the same)
ITEMS = {
    "5058310073574130132": "three link placeholders, their URLs in target[]; an emoji code",
    "649135209600812685": "mainSmallVideo: video_src, imgSrc a cover string",
    "4000827144578526068": "text only: imgSrc is the empty string",
    "4859845810994736102": "emoji outside the BMP",
    "6126964907242091815": "video: .mp4 in src, no origin_title, no display_name",
    "3944002059961841304": "nine images",
    "3605739618364337173": "isCut 1: title cut with ..., origin_title whole",
    "5066278174426017450": "dynamic with layout video_play: covers in imgSrc",
    "5196358861000439079": "origin_title starts with two newlines",
    "4945115501853884525": "no text, one image",
}


def envelope(n: int) -> dict:
    text = (SRC / f"list_{n:02d}.txt").read_text(encoding="utf-8")
    m = JSONP_RE.fullmatch(text)
    if m is None:
        raise SystemExit(f"list_{n:02d}.txt: not JSONP")
    return json.loads(m.group(1))


def main() -> None:
    DST.mkdir(parents=True, exist_ok=True)
    found = {}
    for n in range(1, PAGES + 1):
        for item in envelope(n)["data"]["list"]:
            if item["feed_id"] in ITEMS:
                found[item["feed_id"]] = item
    missing = set(ITEMS) - set(found)
    if missing:
        raise SystemExit(f"items not found in the spike pages: {sorted(missing)}")
    first = envelope(1)
    first["data"]["list"] = list(found.values())  # pages are read in feed order
    body = "callback(" + json.dumps(first, ensure_ascii=False, separators=(",", ":")) + ")"
    (DST / "list_items.txt").write_bytes(body.encode("utf-8"))
    for src, dst in [
        ("list_28.txt", "list_last.txt"),
        ("probe_fanchive_ua_min_params.txt", "list_refused.txt"),
        ("p_main_1.txt", "not_jsonp.html"),
    ]:
        shutil.copyfile(SRC / src, DST / dst)
    home = (SRC / HOME).read_bytes()
    for real, fake in FAKE.items():
        if home.count(real) != 1:
            raise SystemExit(f"{HOME}: {real!r} occurs {home.count(real)} times, not once")
        home = home.replace(real, fake)
    (DST / "home.html").write_bytes(home)
    for path in sorted(DST.iterdir()):
        print(f"{path.name}: {path.stat().st_size} B")


if __name__ == "__main__":
    main()
