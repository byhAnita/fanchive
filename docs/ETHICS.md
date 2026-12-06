# Crawling and publishing rules

These rules are part of the design. Not legal advice. When in doubt, collect less and show less.

## Crawling

- Crawl only **public** content from the accounts, bars and sites named in a pack.
- Use your **own** login when one is needed. No account farms.
- Do **not** bypass captchas, paywalls, encryption or other access controls.
- Be slow and polite: low request rates, backoff on errors, stop on blocks.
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
- Remember that GDPR may apply to the maintainer (EU-based) even for public posts.

## The agent

- Answers only from the archive, with citations that are checked on the server.
- Says "not in the archive" instead of guessing.
- Does not judge private disputes between people or speculate about motives.
- Never stores users' API keys.
