# Sources

Per-platform notes: endpoints, limits, quirks, volumes. Every claim is dated and marked **probed** (seen in a real response) or **unverified** (believed, not checked).

## Baidu homepage mirror of 厉娜's Weibo (demo)

URL: `https://mbd.baidu.com/webpage?action=home&type=newhome&context={"uk":"eO3agWmkU93jUJMheEtsCw"}` (the `context` is URL-encoded in practice)

Baidu republishes the idol's Weibo posts on her Baidu homepage. The mangou.dev 飞雪档案馆 developer used it as their Weibo source.

Probe 2026-12-06 (one GET, mobile Safari user agent, no login):

- **probed**: HTTP 200, UTF-8, 21.6 KB. The HTML is a single-page app shell. Profile data sits in an inline `window.runtime = {...}` object: `account_type: celebrity`, `content_num: "273"`, `fans_num: "1939"`. Parse it with `json.JSONDecoder().raw_decode`, because other script follows the object.
- **probed**: the feed is **not** in the HTML. The bundle `profile.<hash>.js` on `mbdp02.bdstatic.com` loads it through XHR. Single items are linked as `dynamic?action=dynamic&context={"feed_id":...,"ugc":0|1,"anchor":""}`. The list endpoint was not identified.
- **unverified**: the date range of the 273 items; whether they include the 2009–2015 posts; whether long posts are complete; whether the Weibo `mid` is exposed; whether the list endpoint needs signed parameters.

Spike 2026-12-06 (static reading of `profile.3aa16d4c.js`, then 6 requests by hand, 2–3 s apart, no login):

- **probed**: the list endpoint is `GET https://mbd.baidu.com/webpage?type=newhome&action=dynamic&format=jsonp` with `tab` (`main` = 全部, `dynamic` = 动态), `num=10`, `uk`, `user_type=star`, `params` (a JSON blob the page embeds in `runtime.user.tabs[].url`) and `callback`. The response is JSONP: `callback({"data": {...}})`.
- **read in the bundle, not yet seen working**: pagination is a cursor. The response's `data.query` (e.g. `{"ctime": ...}`) is merged into the next request; `data.hasMore` says whether to continue. Expect ~28 pages for 273 items.
- **probed**: without cookies the endpoint returns a 1.8 KB HTML 404 page ("哎呀迷路了"), HTTP 200. With the visitor cookie the home page sets (`Hmery-Time`) and a Referer, it returns JSON, but `list`, `hasMore` and `query.ctime` are all `null`.
- **probed**: the home page sets `Hmery-Time=<number>` and writes the same number into `runtime.staticMap.timestamp`; the bundle sends it back as the `Tenger-Mhor` query parameter. This looks like an anti-scraping token. **Not tried**: replaying it by hand. Stopped there because ETHICS.md forbids bypassing access controls; the way forward is Yuhan's decision (see the handoff block in `CLAUDE.md`).
- Spike files are in `data/raw/baidu_mirror/spike/` (git-ignored): `home.html`, the two bundles, the failed responses.

Spike 2026-12-06, after Yuhan's decision to send the visitor token back (`scripts/spike/baidu_mirror.py`; 29 requests, 3 s apart, no login; exception recorded in ETHICS.md):

- **probed**: the token is the same value in the `Hmery-Time` cookie and `runtime.staticMap.timestamp` (3445898827 on two loads hours apart, so not per-request). With it, the list call works. Parameters as the bundle's `getListData` sends them: the `main` tab URL from `runtime.user.tabs`, plus `format=jsonp`, `otherext=h5_<data-version>`, `Tenger-Mhor=<token>`, `sid=`, `timeout=5000`, `ext={"uk":...,"lastcontent_nid":""}`, `callback`; Referer = the home page.
- **probed**: cursor pagination works. `data.query.ctime` from one response goes into the next request; `hasMore` turns 0 on the last page. **28 pages, 273 items, 273 unique `feed_id`.**
- **probed**: dates (`dynamic_ctime`, Unix seconds) run **2018-12-07 to 2026-12-02**. Per year: 2018: 7, 2019: 24, 2020: 77, 2021: 32, 2022: 14, 2023: 14, 2024: 36, 2025: 32, 2026: 37. **No 2009–2018 posts: the mirror does not cover her early years.** Types: 252 `dynamic`, 12 `video`, 9 `mainSmallVideo`.
- **probed**: items carry `source_from: weibo_spider` (Baidu copied them from Weibo) but no Weibo `mid`; `third_id` is empty.
- **not checked**: whether long posts are complete; reposted content; images.
- **read from the spike files (2026-12-06, for `normalize()`)**: post text (`title`) keeps Weibo emoji codes as bracketed text, 13 distinct: `[笑哭]` ×8, `[心]` ×6, `[三哈]` ×6, `[并不简单]` ×4, `[挤眼]` ×4, `[二哈]` ×4, `[话筒]`, `[捂脸]`, `[haha]`, `[惊哭]`, `[喵喵]`, `[摊手]`, `[太阳]`, `[害羞]` ×2 each. Links appear as placeholders `[网页链接]`, `[网页链接1]`, `[网页链接2]`, with the URL elsewhere in the item (**unverified** where; check in step 5). 61 emoji outside the BMP (🐱 ×8, 🏝 ×5, …). Baidu's own bundle shows `[...]` as an icon only when the name is in its icon list (`emojiHandle` / `getIconByText`).
- **Verdict: go for 2018-12 onward, no-go for the early years.** Yuhan decided 2026-12-06: keep the mirror in the demo for 2018-12 onward; the direct Weibo adapter becomes the first source after the demo (DESIGN §13).

Read from the 273 spike items for the parser (2026-12-07, no requests):

- **probed**: every item has a top-level `feed_id` (273 unique), `dynamic_ctime` (Unix seconds) and `itemType`: `dynamic` 252, `video` 12, `mainSmallVideo` 9. `itemData.url` is the item's own page: `.../newspage/data/dtlandingwise?nid=dt_<feed_id>` (231) or `.../videoshare?nid=sv_<id>` (42). No like, comment or repost counts (only a `comment_num_id`). `ugc_forward_resource` is null on all 252 `dynamic` items: no reposts in this account's feed.
- **probed**: the text of a `dynamic` item is in `itemData.origin_title`. `itemData.title` is a display copy: cut with `...` when `isCut` is 1 (1 item: 148 code points shown, the full post in `origin_title`), and differing in leading or trailing whitespace in 25 others (`


` at the end, `

` at the start). `video` and `mainSmallVideo` items have only `title`. Longest text: 149 code points; none ends in `...`. **unverified**: whether a Weibo long post (over 140 characters, "全文") would come through whole; none in this feed is long enough to tell. Checked again on the 274 loaded posts (2026-12-10, dev database): longest 149 code points, ending on a complete sentence ("...希望这首歌你们能喜欢"); the only text ending in an ellipsis is a 10-character post whose own last character is `…`; no `全文`. So nothing in this feed is cut, and the question stays open only for a source with longer posts (`weibo_user`, Phase 4).
- **probed**: the URLs behind `[网页链接]` placeholders are in `itemData.target[]`, entries with `type: link`, `key` = the placeholder text (`[网页链接]`, `[网页链接1]`, ...), `url`, `title` (e.g. `QQ音乐`). 4 items, 8 links, all to music platforms. The other 82 targets are `ugctopic` (the `#...#` hashtags, already in the text).
- **probed**: images are `itemData.imgSrc`, a list of objects with `img_origin` (the full image) and `src`; on 20 text-only items it is the empty string `""`, and on the 9 `mainSmallVideo` items a string (the cover). Image hosts `pics0-7.baidu.com/feed/...?token=...`, `b.bdstatic.com`, `f7.baidu.com`, ...; **unverified** whether the `token` in an image URL expires. Videos: `itemType: video` has an `.mp4` in `itemData.src`; `mainSmallVideo` items and `dynamic` items with `layout: video_play` (21) have `itemData.video_src.https`. Their `imgSrc` holds covers (frames of the video), not posted images.
- **probed**: author: `itemData.displaytype_exinfo` (a JSON string) has `display_name: 歌手厉娜` on the 252 `dynamic` and 9 `mainSmallVideo` items; `video` items lack the field.
- **probed**: the item at the head of page 1 is not pinned (`is_top` false on all 273).

Probe 2026-12-07 with the fanchive user agent (3 requests, 3.5 s apart; files in `data/raw/baidu_mirror/spike/probe_fanchive_ua_*`):

- **probed**: the home page is 3.9 KB instead of 21 KB. It still sets `Hmery-Time` and holds the same value in `runtime.staticMap.timestamp` (now `1543256441`: **the token changes** over days; it was `3445898827` on 2026-12-06). But `runtime.user` holds only `uk`, with no `tabs`, and `runtime.foe` is `{"is_need_foe": true, "foe_id": ...}`. The phone-browser user agent of the spike got no `foe` and the full profile. What `foe` asks the browser to do: **unverified** (not followed).
- **probed**: the list call with the fanchive user agent, the new token, the cookie, the Referer and the spike's full parameter set (including the `params` profile blob copied from the spike's tab URL) returns 10 items, `hasMore` 1 and a cursor: the same first items as the spike.
- **probed**: the same call with only `tab`, `num`, `uk`, `user_type`, `type`, `action`, `format`, `Tenger-Mhor`, `callback` returns 233 bytes: `{"data": {"user": {...}, "foe": {"is_need_foe": true, ...}}}`, no list. Stopped there: finding which parameter the server checks would be trial and error against a bot check.
- **Decided (Yuhan, 2026-12-07): option A.** Keep the fanchive user agent and send the spike's parameter set: the main tab URL and the page's `data-version` (`20261028145235`) copied from the spike's browser page (`data/raw/baidu_mirror/spike/home.html`) into the pack entry as `browser_tab_url` and `browser_page_version`. To refresh them after Baidu changes its page: open `https://mbd.baidu.com/webpage?action=home&type=newhome&context={"uk":"<uk>"}` in a phone browser, and copy `runtime.user.tabs[id=main].url` and the `data-version` attribute. Rejected: a browser user agent (it hides who we are from a bot check; ETHICS.md), dropping the mirror.

- **probed 2026-12-07, first real crawl** (`fanchive crawl`, option A, fanchive user agent; 29 requests 3 s apart, 1 min 26 s; run `data/raw/weibo/lina_weibo_baidu/20261207T061617Z/`): home page 3415 B with a token; 28 list pages, none refused; **274 items**, all unique and all parsed: the spike's 273 plus one posted that morning. Dates 2018-12-07 to 2026-12-07 (Asia/Shanghai); per year 2018: 7, 2019: 24, 2020: 77, 2021: 32, 2022: 14, 2023: 14, 2024: 36, 2025: 32, 2026: 38; 589 media refs; 1 item with empty text. Loaded into the dev database: 274 inserted, a reload 274 unchanged.

Original spike plan: open the page in a headless browser (Playwright), record the JSON responses as it scrolls, save them to `data/raw/baidu_mirror/`. If the list call turns out to be a plain GET with a cursor, replay it with httpx and drop the browser.

## Sina blog 厉娜 (demo)

- Mobile: `https://blog.sina.cn/dpool/blog/nana223`. Desktop: `http://blog.sina.com.cn/u/1282376182`.
- **probed 2026-12-06**: HTTP 200, `charset=utf-8`, title 厉娜的博客, `blogerUid: 1282376182`, `blogerHost: nana223`, "我已经发表 51 篇文章". On the mobile page the post list loads through JavaScript ("加载中").
Spike 2026-12-06 (`scripts/spike/sina_blog.py`, 5 requests, 3 s apart, no login; raw responses in `data/raw/sina_blog/spike/`, git-ignored):

- **probed**: `robots.txt` disallows only `/admin/`, `/include/`, `/html/`, `/queue/`, `/config/`; `/s/` (lists and posts) is allowed. `http://` redirects (302) to `https://`.
- **probed**: the desktop article list `https://blog.sina.com.cn/s/articlelist_1282376182_0_{page}.html` renders server-side. 50 entries per page, 2 pages ("共2页"), **51 posts, 51 unique ids**. Each entry has the post id (`blog_<id>.html`), title (HTML entities, e.g. `&nbsp;`) and a minute-precision date in `<span class="atc_tm SG_txtc">`.
- **probed**: dates run **2007-03-16 20:50 to 2010-03-08 17:28** (as displayed; Asia/Shanghai assumed). Per year: 2007: 25, 2008: 6, 2009: 13, 2010: 7. **There are no 2006 posts.**
- **probed**: the oldest post (娜娜搬新家, `4c6f81f6010007zq`) says she moved here because she forgot the password of her previous blog. **unverified**: where that earlier blog is; it may hold 2006-era posts. A lead for Phase 4.
- **probed**: encoding. List pages: header `text/html; charset=UTF-8`, meta `utf-8`. Post pages: header `text/html` **without** charset, meta `utf-8`. All four responses decode as UTF-8, including the 2007 post. Decode by the meta tag, not the header.
- **probed**: post page `https://blog.sina.com.cn/s/blog_<id>.html`. Time with seconds in `<span class="time SG_txtc">(2007-03-16 20:50:25)</span>`. Body in `<div id="sina_keyword_ad_area2" class="articalContent ...">`.
- **probed**: images come in two shapes. 2007: lazy-loaded `<img src="...sg_trans.gif" real_src="http://s5.sinaimg.cn/orignal/...">` (the `src` is a placeholder). 2010: no `<img>`, only links with a truncated host, `<a href="http://s8/middle/...">http://s8/middle/...</a>`, so a naive text extraction returns URLs as text. The newest post (《忘》) is images only. The parser must drop both shapes from `text` and keep them as media references. **unverified**: that `http://s8/...` means `http://s8.sinaimg.cn/...` (the 2007 images use that host); the parser stores the URL as found. The 2007 post also has an inline emoticon (`blog.sina.com.cn/images/face/004.gif`); it is kept in `media` like any image.
- **not checked**: comments (loaded separately, not needed for the demo); the mobile `blog.sina.cn` page.
- **probed 2026-12-06, first real crawl** (`fanchive crawl`, 53 requests 3 s apart, 2 min 37 s; run `data/raw/sina_blog/lina_blog/20261206T091348Z/`): 2 list pages and 51 posts, all HTTP 200, no 404. `parse()` reads all 51 without error; years 2007: 25, 2008: 6, 2009: 13, 2010: 7, the same as the list dates. 8 posts have empty `text` (images only). No bracketed code such as `[转载]` in any title or body, so the emoji-code rule (DESIGN §6) blanks nothing in this blog. Media URLs by host: `album.sina.com.cn/pic/<id>` 80, `blog.sina.com.cn` 23, `blogimg.sinajs.cn` (emoticons) 10, `sN.sinaimg.cn` the rest. **unverified**: whether the `album.sina.com.cn/pic/` URLs still serve images (see the image probe below: not to us).
- **Verdict: go.** Plain GETs, no token, no login; 2 list pages + 51 posts = 53 requests for the full crawl.

## Image probe (2026-12-08)

Question (DESIGN §9.1): can our page show the archived images straight from their hosts (we host no media, DESIGN §1)? `scripts/spike/media_probe.py`, Yuhan's OK, stdlib, our user agent, no cookies, 3 s apart. 6 images × 3 ways = 18 requests, plus 9 redirects that urllib followed to Sina's placeholder (27 in all). Ways: a foreign `Referer` (our GitHub page; what a plain `<img>` on another site sends), no `Referer` (what `referrerpolicy="no-referrer"` sends), `https://` with no `Referer` (what a browser does when it upgrades an `http://` image on an https page). Bodies and `results.json` in `data/raw/media_probe/20261208T051029Z/`.

Media hosts in the dev database: blog 188 (`album.sina.com.cn` 80, `sN.sinaimg.cn` 53, truncated `http://sN/...` 16, `blog.sina.com.cn` 23 and `*.sinajs.cn` 14, the sampled ones emoticons, `my.blog.sina.com.cn` 2); mirror 589 (`pics0-7.baidu.com` 520 images, `b.bdstatic.com` 26 images, `vd3.bdstatic.com` 43 videos).

| Image | Foreign Referer | No Referer | https, no Referer |
| --- | --- | --- | --- |
| blog `s5.sinaimg.cn/orignal/` 2007 | placeholder | placeholder | placeholder |
| blog `s5.sinaimg.cn/bmiddle/` 2007 | placeholder | placeholder | placeholder |
| blog `album.sina.com.cn/pic/` 2007 | placeholder | placeholder | placeholder |
| mirror `pics0.baidu.com` 2019 | 403 | timeout (20 s) | **200 JPEG, 47 KB** |
| mirror `pics5.baidu.com` 2026 | 403 | timeout | TLS handshake timeout |
| mirror `b.bdstatic.com` 2018 | **200 JPEG, 156 KB** | timeout | TLS handshake timeout |

- **probed**: every Sina blog image answers 200 after a redirect to `image2.sina.com.cn/blog/tmpl/v3/images/default_s_bmiddle.gif`, Sina's grey "image unavailable" tile (7092 bytes, same hash for all 9). No Referer and https do not help. **unverified**: whether the photos still exist and show with Sina's own Referer (on Sina's page); a browser on our site cannot send that, so for our page they are unavailable either way.
- **probed**: `pics*.baidu.com` refuses a foreign Referer with 403 (nginx-style page, server `JSP3/2.0.14`): hotlink protection. With no Referer over https the 2019 image loaded; the `token=` in its URL, from 2019, still works.
- **probed**: `b.bdstatic.com` serves with a foreign Referer.
- **unverified**: the cause of the 5 timeouts (both no-Referer http requests to Baidu, and two https handshakes). They may be network trouble on this machine or a slow path Baidu gives such requests; a browser test from Yuhan's phone would settle what a reader actually sees.
- The blog's emoticons are media of type `emoticon` from parser `sina_blog:2` (2026-12-09), so they never count as photos. Measured on the saved run: 39 of 188 media, under `blog.sina.com.cn/images/face/` 23, `blogimg.sinajs.cn/images/control/face/` 10, `simg.sinajs.cn/blog/images/face/` 4, `my.blog.sina.com.cn/images/face/` 2; the other 149 are photos (DESIGN 9.2 7a).

## Later sources (Phase 4)

Tieba, Wayback CDX, direct Weibo and mangou.dev: see DESIGN §5.4. Not probed yet.
