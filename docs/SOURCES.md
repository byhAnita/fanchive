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

Original spike plan: open the page in a headless browser (Playwright), record the JSON responses as it scrolls, save them to `data/raw/baidu_mirror/`. If the list call turns out to be a plain GET with a cursor, replay it with httpx and drop the browser.

## Sina blog 厉娜 (demo)

- Mobile: `https://blog.sina.cn/dpool/blog/nana223`. Desktop: `http://blog.sina.com.cn/u/1282376182`.
- **probed 2026-12-06**: HTTP 200, `charset=utf-8`, title 厉娜的博客, `blogerUid: 1282376182`, `blogerHost: nana223`, "我已经发表 51 篇文章". On the mobile page the post list loads through JavaScript ("加载中").
- **unverified**: the desktop article list (`blog.sina.com.cn/s/articlelist_1282376182_0_1.html`) renders server-side; post dates and encoding of 2006-era posts.

## Later sources (Phase 4)

Tieba, Wayback CDX, direct Weibo and mangou.dev: see DESIGN §5.4. Not probed yet.
