# Baidu mirror fixtures

Responses from the Baidu homepage mirror of 厉娜's public Weibo (`uk=eO3agWmkU93jUJMheEtsCw`), from the spike of 2026-12-06 (`scripts/spike/baidu_mirror.py`) and the probe of 2026-12-07 (docs/SOURCES.md). Made by `scripts/fixtures/trim_baidu_mirror.py` from `data/raw/baidu_mirror/spike/`.

| File | What | How made |
|---|---|---|
| `list_items.txt` | page 1's JSONP envelope (`hasMore` 1, its cursor) holding 10 items chosen from all 28 pages, one per case below, in feed order | items unchanged, envelope re-serialized compactly |
| `list_last.txt` | page 28, the last: 3 items, `hasMore` 0, a cursor all the same | byte for byte |
| `list_refused.txt` | a list call the server refused: `foe.is_need_foe`, `list: null`, no `errno` | byte for byte |
| `not_jsonp.html` | Baidu's HTML "lost" page, returned with HTTP 200 to a call without the visitor cookie | byte for byte |
| `home.html` | the home page our own user agent got on 2026-12-07 (3.9 KB: the token, `foe`, no tabs) | byte for byte, except the token (`1000000001`) and `foe_id`, which are fake |

Items in `list_items.txt`:

| feed_id | Case |
|---|---|
| 4859845810994736102 | emoji outside the BMP |
| 4000827144578526068 | text only: `imgSrc` is `""` |
| 649135209600812685 | `mainSmallVideo`: `video_src`, `imgSrc` a cover string |
| 5058310073574130132 | three link placeholders (`[网页链接]`, `[网页链接1]`, `[网页链接2]`), their URLs in `target[]`; an emoji code `[心]` |
| 6126964907242091815 | `video`: `.mp4` in `src`, no `origin_title`, no `display_name` |
| 3944002059961841304 | nine images |
| 3605739618364337173 | `isCut` 1: `title` cut with `...`, `origin_title` whole |
| 5066278174426017450 | `dynamic` with `layout: video_play`: covers in `imgSrc` |
| 5196358861000439079 | `origin_title` starts with two newlines |
| 4945115501853884525 | no text, one image |

`.gitattributes` marks this folder `-text`, so git stores the bytes as written.

`expected.json` holds what the tests expect for each item, written by hand from reading the raw fields (never generated from parser output).
