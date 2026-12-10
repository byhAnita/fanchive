# Crawling and publishing rules

These rules are part of the design. Not legal advice. When in doubt, collect less and show less.

## Crawling

- Crawl only **public** content from the accounts, bars and sites named in a pack.
- Use your **own** login when one is needed. No account farms.
- Do **not** bypass captchas, paywalls, encryption or other access controls.
- One exception, decided by Yuhan on 2026-12-06: a token that a public page hands to **every anonymous visitor** (a cookie or page value that the page's own script sends back with its requests) may be sent back by our code in the same way. Limits: no login, no forged signatures or device ids, no reverse-engineered cryptography. If the site starts asking for a captcha, a login or a computed signature, stop. Used so far only for the Baidu mirror (`Hmery-Time`, sent back as the cookie and as the `Tenger-Mhor` parameter, as the page's script does). The crawler still names itself (`fanchive/<version>`), never a browser; Baidu then leaves the list call's parameters out of its page, so the crawler sends the set copied once from the page a browser got (decided by Yuhan 2026-12-07; DESIGN 5.4). A refused call stops the crawl; a second refusal in a new run means stop. Why: the requests and the data are the same as a browser's; a manual browser capture (HAR) would get the same bytes, less conveniently.
- Be slow and polite: low request rates, backoff on errors, stop on blocks. In code (`fetch/`, DESIGN §5.5): at least 3 s between requests, a lower setting is refused; 401/403 and other unexpected statuses stop the crawl at once.
- Prefer the Internet Archive for old media pages when a snapshot exists.
- Do not copy code from projects with incompatible licenses (e.g. MediaCrawler's non-commercial license) into this MIT repo.

## Storing

- Raw data stays local in `data/` and is never committed.
- Cookies and API keys stay in `data/cookies/` or `.env`, never in git, never in snapshots.
- Do not collect private profile data (follower lists, locations, contacts).

## Publishing (public instance)

- Show names only for public roles: the idol, studio, company, official fan club, media.
- Show ordinary fans as stable pseudonyms; never expose their profiles.
- Show snippets plus a link to the original or archived page; full text for the idol's own, official and featured content.
- Credit curated sources (e.g. the mangou.dev 飞雪档案馆) and use them only with permission.
- Keep a visible takedown contact and act on requests quickly.
- Say plainly what a takedown can and cannot do: the static build (DESIGN §11.2) serves the whole archive as one file, so a removed post disappears from the site at the next deploy but stays in copies visitors already downloaded. The file is not cached for offline use, to keep those copies fewer.
- Remember that GDPR may apply to the maintainer (EU-based) even for public posts.

## The agent

- Answers only from the archive, with citations that are checked on the server.
- Says "not in the archive" instead of guessing.
- Does not judge private disputes between people or speculate about motives.
- Never stores users' API keys.
