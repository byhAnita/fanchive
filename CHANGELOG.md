# Changelog

Versions follow [Semantic Versioning](https://semver.org/). Before 1.0, a minor version may change anything.

## 0.6.1 (2026-12-14)

- Fact-check page: the intro, the cost line and the guide say the model reads every post and that the first check with a key costs more (they still described 0.5.0).

## 0.6.0 (2026-12-13)

- Fact-check: the model reads the whole archive (every post, oldest first, placed before the sentence so DeepSeek caches it) instead of the 8 posts retrieval picks; retrieval stays as the fallback past a size guard and as the server switch `AGENT_CONTEXT=retrieved`. Test split accuracy 99.2% against 83% for 0.5.0 (`docs/EVAL.md`, runs L and G).
- Fact-check: a claim about one event (an MV, a trip) is read as the event the posts describe, so another date, season, place or person contradicts it.
- Fact-check: a reply that is not the JSON asked for is retried once, like a blank one.
- The result says the model read all posts instead of listing them; About explains that the first check with a key costs more.
- `fanchive eval claims`: the shipped path is the default (`--context all`, layout follows it).
- Eval set: ten English dev claims (dev is now 30); c26's two MV posts noted as near.

## 0.5.0 (2026-12-13)

Phase 3 of the [roadmap](docs/ROADMAP.md), second part: **check a sentence against the archive** ([DESIGN.md](docs/DESIGN.md) §10.1, 3-3 and 3-4). It uses the visitor's own DeepSeek API key; the server holds none.

### API

- `POST /api/agent/verify` takes a sentence about the idol, finds the 8 closest posts (character bigrams and the embedding model) and asks the model whether they support it, say otherwise, or settle nothing. The answer cites posts by date with quotes, and the server drops any quote not found word for word in the post it names.
- The key comes in the `Authorization` header for that one request: never stored, never logged (checked with a canary key in every log). Calls are limited per visitor (5 at once, then 5 a minute; 4 running at a time across the server).
- `lang` (`zh` or `en`, required) sets the language of the reason; it follows the app's language, not the sentence's.
- `GET /api/agent/providers` lists the providers and models the page may use, with the link to get a key.
- Each call logs its tokens, cache hits, cost, latency and the model that answered, without the key.
- Off unless `AGENT_ENABLED=1` (the rollback switch: off answers 503 `agent_unavailable`, search unchanged).

### Web app

- A **Check a sentence** (核实一句话) card on the home page opens `/check`: type the sentence, tap **Check**, read the verdict, the reason and the quoted posts, each linked.
- Model and key live in a panel with a four-step guide to getting a DeepSeek key. The key stays in the tab's memory unless **Remember on this device** is ticked.
- The panel shows this tab's usage: checks, average time, cache hits and total cost.
- The About page says where the sentence and the key go.

## 0.4.0 (2026-12-12)

Phase 3 of the [roadmap](docs/ROADMAP.md), first part: **search by meaning** ([DESIGN.md](docs/DESIGN.md) §10.1).

### API

- `/api/search?q=...&sort=semantic` ranks the 50 posts closest to the text: keyword matches and a small multilingual embedding model (e5-small), fused by rank. A paraphrase or an English query now finds posts that share no word with it.
- The model loads when `fanchive serve` starts (`SEMANTIC_MODEL`, `MODELS_DIR`). The server refuses to start when no post has a vector; with the model off, the ranking answers 503 `semantic_unavailable` and keyword search is unchanged.
- The embedding runtime (ONNX Runtime) no longer sends usage telemetry to Microsoft: its Linux build did so by default, found by a packet capture.
- The first search after a database restart no longer fails with 503: the API checks a pooled connection before using it.

### Web app

- The home search box ranks by relevance (最相关在前). The results page offers 最相关在前 / 最早在前 / 最新在前 and moves the words between the two kinds of search; the count line says "按相关度排列的前 N 条".
- When the server cannot rank, the app says so and links the same words newest first.

## 0.3.0 (2026-12-11)

Phase 2b of the [roadmap](docs/ROADMAP.md): **search is back online**. The API runs on a small server (AWS Lightsail, Stockholm) behind Caddy with HTTPS, and the web app on GitHub Pages calls it ([DESIGN.md](docs/DESIGN.md) §11.3).

### Server

- `docker-compose.prod.yml`: Postgres 16, the API and Caddy (the only service with open ports; certificate from Let's Encrypt). Checked from 12 cities in mainland China: all answered, round trip about 0.2 s.
- Search is limited per visitor (IPv4 address, or IPv6 /64): 30 at once, then 30 a minute. Over the limit the API answers 429 with `Retry-After`, and the app says 搜索太频繁了 / Too many searches. The client address comes only from Caddy; a forged `X-Forwarded-For` is ignored.
- Every JSON answer says `charset=utf-8`, so Chinese text reads correctly when the API is opened in a browser.
- Nightly database backup (`deploy/backup.sh`), the last 7 kept, each checked with `pg_restore --list`.

### Web app

- Built in API mode: the search box, word filters and advanced search are back.
- The static-mode archive stays attached to this release, so the site can go back to browse-only by removing one repository variable.

## 0.2.0 (2026-12-10)

Phase 2a of the [roadmap](docs/ROADMAP.md): the web app goes online on GitHub Pages in **static mode**, browse only, with no server ([DESIGN.md](docs/DESIGN.md) §11.2). Search comes with the server in 0.3.0.

### Static mode

- `fanchive export-static` writes the whole archive (325 posts) to one `archive.json` from the API's own answers, plus its SHA-256 hash.
- The archive is attached to the GitHub Release; the Pages deploy downloads it and refuses it unless its hash matches `web/static-data.sha256` in the tagged commit.
- The app reads years, sources, filters and posts from that file. The search box and word filters are hidden; an old search link says search comes later and offers the same years without the words. About says this version browses only.
- The archive is not stored for offline use; offline, the app opens and says reading needs the network.
- Takedown in static mode: export again and release a patch version ([CONTRIBUTING.md](CONTRIBUTING.md)).

## 0.1.0 (2026-12-10)

First release: Phase 1 of the [roadmap](docs/ROADMAP.md). Everything runs on one machine; nothing is hosted publicly yet.

### Crawler and data

- Source packs in YAML, checked on load; the first pack is 厉娜 ([packs/lina.yaml](packs/lina.yaml)).
- Two adapters: `sina_blog` (her Sina blog, 51 posts, 2007 to 2010) and `baidu_mirror` (her Weibo posts as mirrored on her Baidu homepage, 274 posts, 2018 to 2026).
- `fanchive crawl`: at least 3 s between requests, retries with fixed waits, every raw response saved before parsing, and an interrupted run resumes where it stopped.
- `fanchive load`: one transaction per run into Postgres 16, rows that did not change are not written; Alembic migrations.
- One `normalize()` for posts and queries: traditional to simplified, full-width to half-width, case-folded, with the text length kept so highlights land on the right characters.

### Search and API

- Keyword search (all, any, not) and regex search, with year, source, platform and account-type filters, a timeout on every search, and highlighted snippets.
- FastAPI: `/api/search`, `/api/documents/{id}` (with earlier and later post ids), `/api/sources`, `/api/health`; OpenAPI docs at `/api/docs`. Fan posts are never served in full (privacy rules in [DESIGN.md](docs/DESIGN.md) §5.3).
- `fanchive search` on the command line.

### Web app

- React PWA in Chinese and English, light and dark, two text sizes.
- Home: cover with her profile, year strip, Read from the start, search box.
- Search results with filters and advanced search, both kept in the URL; post pages with Earlier / Later and links to the original.
- About: how to use, profile with a source for every fact, sources with posts per year, privacy and removal, contact.
- Installable as an app named Fanchive; opens offline.
- Colours derived from one pack colour and checked for contrast.

### Quality

- CI on every push: tracked-files guard, ruff, mypy (strict), pytest with integration tests against Postgres, TypeScript, ESLint, vitest, the web build.
- Every new test was checked against a deliberately broken version of the code.
