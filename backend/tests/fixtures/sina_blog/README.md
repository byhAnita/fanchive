# Sina blog fixtures

Trimmed copies of pages from 厉娜's public Sina blog (`blog.sina.com.cn/u/1282376182`), fetched 2026-12-06 by `scripts/spike/sina_blog.py`. Made from the raw pages by `scripts/fixtures/trim_sina_blog.py`, which keeps the original bytes of the parts the parser reads (charset meta, title, owner nickname, the article or the list) and drops sidebars, scripts and anything by other users.

| File | Page | Served `Content-Type` |
|---|---|---|
| `post_4c6f81f6010007zq.html` | oldest post (2007-03-16), lazy-loaded `<img real_src=...>` | `text/html` (no charset) |
| `post_4c6f81f60100hbps.html` | newest post (2010-03-08), images only, as truncated `http://sN/...` links | `text/html` (no charset) |
| `list_1.html` | article list page 1, cut to its first 3 of 50 entries | `text/html; charset=UTF-8` |
| `list_2.html` | article list page 2 (1 entry) | `text/html; charset=UTF-8` |

`.gitattributes` marks this folder `-text`, so git stores the bytes as fetched.

`expected.json` holds the titles and text the tests expect, written by hand from reading the pages (never generated from parser output).
