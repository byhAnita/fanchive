# Sources

Per-platform notes: endpoints, limits, quirks, volumes. Every claim is dated and marked **probed** (seen in a real response) or **unverified** (believed, not checked).

## Baidu homepage mirror of 厉娜's Weibo (demo)

URL: `https://mbd.baidu.com/webpage?action=home&type=newhome&context={"uk":"eO3agWmkU93jUJMheEtsCw"}` (the `context` is URL-encoded in practice)

Baidu republishes the idol's Weibo posts on her Baidu homepage. The mangou.dev 飞雪档案馆 developer used it as their Weibo source.

Probe 2026-12-06 (one GET, mobile Safari user agent, no login):

- **probed**: HTTP 200, UTF-8, 21.6 KB. The HTML is a single-page app shell. Profile data sits in an inline `window.runtime = {...}` object: `account_type: celebrity`, `content_num: "273"`, `fans_num: "1939"`. Parse it with `json.JSONDecoder().raw_decode`, because other script follows the object.
- **probed**: the feed is **not** in the HTML. The bundle `profile.<hash>.js` on `mbdp02.bdstatic.com` loads it through XHR. Single items are linked as `dynamic?action=dynamic&context={"feed_id":...,"ugc":0|1,"anchor":""}`. The list endpoint was not identified.
- **unverified**: the date range of the 273 items; whether they include the 2009–2015 posts; whether long posts are complete; whether the Weibo `mid` is exposed; whether the list endpoint needs signed parameters.

Spike plan: open the page in a headless browser (Playwright), record the JSON responses as it scrolls, save them to `data/raw/baidu_mirror/`. If the list call turns out to be a plain GET with a cursor, replay it with httpx and drop the browser.

## Sina blog 厉娜 (demo)

- Mobile: `https://blog.sina.cn/dpool/blog/nana223`. Desktop: `http://blog.sina.com.cn/u/1282376182`.
- **probed 2026-12-06**: HTTP 200, `charset=utf-8`, title 厉娜的博客, `blogerUid: 1282376182`, `blogerHost: nana223`, "我已经发表 51 篇文章". On the mobile page the post list loads through JavaScript ("加载中").
- **unverified**: the desktop article list (`blog.sina.com.cn/s/articlelist_1282376182_0_1.html`) renders server-side; post dates and encoding of 2006-era posts.

## Later sources (Phase 4)

Tieba, Wayback CDX, direct Weibo and mangou.dev: see DESIGN §5.4. Not probed yet.
