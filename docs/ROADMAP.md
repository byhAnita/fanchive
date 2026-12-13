# Roadmap

Rough, part-time estimates (guesses, not measurements). The spike decides whether the plan holds.

Order, decided 2026-12-06: a thin demo on **two of the idol's own accounts** first, then the semantic search and fact-check agent, and only then more sources. Coverage grows after the full pipeline works end to end, not before.

## Phase 0: Setup and spike (1–2 weeks)

Goal: prove that 厉娜's Weibo mirror and Sina blog can be collected, with dates going back to the early years.

- [x] `git init`, branches `main` and `dev` (see [CONTRIBUTING.md](../CONTRIBUTING.md)); public GitHub repo, MIT license
- [x] Data-flow diagrams before any code: [DATAFLOW.md](DATAFLOW.md)
- [x] README in en and zh
- [x] Repo skeleton per [DESIGN.md §3](DESIGN.md#3-repository-layout): only the folders Phase 0 uses; the rest appear with their code
- [x] `docker-compose.yml` with Postgres; `uv` project for `backend/`
- [x] CI: ruff + pytest on every push, plus a guard that no `data/`, `.env` or cookie file is tracked
- [x] Spike scripts (throwaway, in `scripts/spike/`):
  - [x] Baidu mirror: find the feed XHR, page through all ~273 items, record the **earliest date** and whether items carry the original Weibo id, full text of long posts, reposted content (273 items, **earliest 2018-12-07**, no Weibo id; reposts: none in the feed; long posts: none over 149 code points, none cut, checked on the loaded data 2026-12-10; see SOURCES.md)
  - [x] Sina blog: list all ~51 posts, fetch one, record dates and encoding (51 posts, 2007-03 to 2010-03, UTF-8; see SOURCES.md)
  - [x] Ask the mangou.dev owner how far back the Baidu mirror goes, and what they found missing (2026-12-06: they replayed the page token with curl; date range not answered)
- [x] Write findings into [SOURCES.md](SOURCES.md)
- [x] Go / no-go per source. If the mirror has no 2009–2015 items, decide before Phase 1 whether a direct Weibo adapter moves up (2026-12-06: both go; the mirror has no early years; Yuhan kept the demo as is, gap 2010–2018 included, and put `weibo_user` first in Phase 4)

## Phase 1: MVP (thin vertical slice)

Goal: search the 厉娜 demo corpus (~320 documents, all from her own accounts: blog 2007–2010, Weibo via the mirror 2018–2026) from a phone.

Order of work (proposed and OK'd by Yuhan 2026-12-06). One adapter end to end first, the simplest one (`sina_blog`: plain GETs, no token), then the second. Each step is one batch: code, tests, docs, commit.

1. **Done 2026-12-06.** **Types and the first parser, no network.** `models.py` (`Document`, `MediaRef` as pydantic models, fields per DESIGN §4.1), `sources/base.py` (`RawItem`, `Source` protocol, registry by pack `type`), `sources/sina_blog.py` with `parse()` only. Fixtures: trimmed copies of the two spike post pages (2007 lazy `real_src` images; 2010 truncated `http://s8/...` links) and of both list pages (page 1 cut to its first 3 entries), in `backend/tests/fixtures/sina_blog/`, made by a script from the spike's raw files. Tests from SOURCES.md facts: title, time with seconds (Asia/Shanghai to UTC, `date_precision=exact`), both image shapes out of `text` and into `media`, list page gives ids but no documents, decoding by `<meta charset>` when the header has none. New dependencies: `pydantic`, `beautifulsoup4` + `lxml` (HTML parser; the spike's regexes break on nesting), `tzdata` (Windows Python has no time-zone database: `ZoneInfo("Asia/Shanghai")` fails there, probed 2026-12-06).
2. **Done 2026-12-06.** **`normalize()`**, length-preserving (DESIGN §6), in `normalize/text.py`: per character NFKC, OpenCC t2s, case-fold, whitespace to a space; emoji codes to spaces; `simplify()` (t2s only) for regex patterns; one function for documents and queries. Tests: hand-written cases in `tests/fixtures/normalize/cases.json`, a Hypothesis property test of the length rule (lone surrogates included), and a document/query offset test. New dependencies: `opencc` 1.4.2, the official binding (wheels for Windows and manylinux; `opencc-python-reimplemented` takes the same import name), and `hypothesis` (dev).
3. **Done 2026-12-06.** **Fetch layer and the crawl command** (DESIGN §5.5). Pack loader with validation (`packs.py`, `pyyaml`), `fetch/` (httpx client, rate limiter with a 3 s floor, retries with fixed waits, raw store under `data/raw/<platform>/<pack key>/<run id>/` with a manifest that is also the checkpoint), `sina_blog.iter_raw()`, `fanchive crawl --pack ... --source lina_blog [--new-run]`. Tests use a fake transport and a fake clock; an autouse fixture makes any real HTTP transport fail. The real crawl: 53 requests, 2 min 37 s, all 51 posts parse (SOURCES.md).
4. **Done 2026-12-06.** **Database** (DESIGN §4.2, §4.3). SQLAlchemy models, Alembic migration for `documents`, `sources`, `crawl_runs`, `aliases`; `fanchive load` (upsert on `(source_key, external_id)`, unchanged rows not written); integration test against the compose Postgres. Two halves: (a) schema and migration, shown to Yuhan as SQL before any database runs it; (b) after her OK, apply, `load`, integration tests. Real load: 51 blog posts, a reload writes nothing. Integration tests run locally and, since 2026-12-07, in CI against a Postgres service container (Yuhan's OK).
5. **Done 2026-12-07.** **`baidu_mirror` adapter**, same pattern as steps 1 and 3 (`platform=weibo`, `via=baidu_mirror`; token handling per ETHICS.md). Two halves: (a) **done 2026-12-07**: `parse()` on fixtures from the spike (10 items, one per case; the last page; a refused call; Baidu's HTML page), registered, pack entry disabled until (b); (b) **done 2026-12-07**: `iter_raw()`; Yuhan chose to keep the fanchive user agent and send the parameter set copied from the browser page (DESIGN 5.4); per-request headers and no cookie jar in `fetch/`; real crawl 274 items, loaded.
6. Search, API, UI sketch, PWA, CI types, tag: the remaining checklist below. (a) **done 2026-12-07**: search core in `search/` and `fanchive search` (DESIGN §7), titles searched through migration 0002 (`title_norm`, Yuhan's OK); (b) **done 2026-12-07**: the FastAPI endpoints (§8): `/api/search`, `/api/documents/{id}` with the §5.3 privacy rules, `/api/sources`, `/api/health`, OpenAPI at `/api/docs`, `fanchive serve`.
7. **PWA** per DESIGN §9.2 (Yuhan's OK 2026-12-09): (a) **done 2026-12-09**: API and pack changes (theme and profile in the pack, exported to the web build; media counts; emoticons not photos; prev/next ids; 503 error type; `fanchive openapi`); (b) **done 2026-12-09**: `web/` skeleton, display settings, cover, year strip, About, CI web job; (c) **done 2026-12-09**: search, document, errors; (d) **done 2026-12-09**: PWA shell and the iPhone check; (e) **done 2026-12-09**: UI polish (DESIGN 9.3). Then README, version 0.1.0 and `CHANGELOG.md` (2026-12-10, DESIGN 9.4), and tag `v0.1.0` on Yuhan's OK.

- [x] `models.py`, `Source` protocol, adapter registry, pack loader with validation
- [x] Raw store, rate limiter, retries, checkpoints
- [x] Adapters: `baidu_mirror`, `sina_blog`. Parser tests on fixtures (`sina_blog` done 2026-12-06; `baidu_mirror` done 2026-12-07)
- [x] Normalization: one `normalize()` for documents and queries, length-preserving (DESIGN §6), encoding from the header and `<meta>` (2026-12-06). Detection for pages that declare nothing moved to Phase 4 (2026-12-10): every page of both sources declares its encoding, so there is nothing to test it on yet
- [x] DB schema + Alembic migrations; `fanchive load` (done 2026-12-06)
- [x] Search: keywords AND/OR/NOT, regex (`~*`) with timeout, year/source filters, highlighted snippets (core and CLI, 2026-12-07)
- [x] FastAPI endpoints per DESIGN §8, OpenAPI docs (2026-12-07; `/api/entities` deferred to alias expansion)
- [x] UI layout sketch, once the search API works end to end (postponed from Phase 0, decided 2026-12-06; v1 and v2, 2026-12-08)
- [x] PWA: Search, Document, Sources, About; zh/en; filters in URL (2026-12-09)
- [x] CI: lint, types, unit + integration tests, web build (2026-12-09; mypy strict on the backend package added 2026-12-10)
- [x] Tag `v0.1.0` (2026-12-10)

## Phase 2: Demo deployment

Split in two (Yuhan, 2026-12-10): browse-only on Pages first, the server with search after (DESIGN §11.2).

### 2a: Static mode on Pages, `v0.2.0`

- [x] `fanchive export-static`: `archive.json` from the API's own functions, its schema in `web/openapi.json`
- [x] PWA static mode: build switch, client answers from `archive.json`, search hidden, `SearchUnavailable` notice
- [x] `pages.yml`: API base optional; without it, the release asset checked against `web/static-data.sha256` (passed on the first deploy, 2026-12-10)
- [x] PWA on GitHub Pages, `https://byhanita.github.io/fanchive/` (chosen 2026-12-10; reachable from mainland China, sometimes slow): **live 2026-12-10**, static mode, pages run 48647640709 green; release asset attached and Pages source set with `gh` (DESIGN §11)
- [x] About page: credits, ethics, takedown contact (done in v0.1.0; browse-only line added)
- [x] Version bump to 0.2.0, CHANGELOG, export + `web/static-data.sha256` (325 documents, 517 312 bytes); release asset attached (CONTRIBUTING "Release")
- [x] Tag `v0.2.0` (`main` 0e146ed, GitHub Release with `archive.json`)

### 2b: Server with search, `v0.3.0`

- [x] Choose the VPS provider and region (options: DESIGN §11.1): AWS Lightsail Stockholm on the free plan (DESIGN §11.3); Yuhan decided to stay, 2026-12-11
- [x] API on a VPS: `docker-compose.prod.yml`, Caddy HTTPS, CORS for the PWA origin (DESIGN §11.3; running 2026-12-11 at `https://16-192-29-119.sslip.io/api/`)
- [x] Reachability from mainland China (DESIGN §11.3 2b-2): online check 2026-12-11, 12 of 12 probes 200, round trip about 0.2 s; a friend of Yuhan's in China: very fast
- [x] Nightly backup on the server, 7 kept, restore checked (DESIGN §11.3 2b-3)
- [ ] Snapshot export/import (a `pg_dump` + `pg_restore` by hand works for now: Commands in `CLAUDE.md`)
- [x] Rate limiting (per IPv4 address / IPv6 /64 on `/api/search`) and caching (`max-age=60` since step 6b) (DESIGN §11.3 2b-3)
- [x] Go-live (2b-4): `FANCHIVE_API_BASE`, Pages in API mode: **live 2026-12-11**, pages run 48747270779 (DESIGN §11.3 2b-4)
- [x] Version bump to 0.3.0, CHANGELOG, tag `v0.3.0` (`main` 2ed66b9, GitHub Release with the static archive for rollback)

## Phase 3: Semantic search and fact-check agent

Plan: DESIGN §10.1 (draft 2026-12-11, open for Yuhan).

- [x] 3-1 Eval sets first: about 30 search queries with relevant ids, 60 labeled claims (20 dev, 40 test) (done 2026-12-11: 31 queries, 60 claims, checked by Yuhan)
- [x] 3-2 pgvector (ADR 0002) + embeddings, hybrid ranking (RRF), `fanchive eval search`: done 2026-12-11 on the laptop; hybrid e5-small recall@10 0.89 against keyword 0.52 (DESIGN 10.1 "3-2 results")
- [x] 3-2b int8 e5-small measured (memory, same eval), `semantic` sort in the API and PWA, server deploy (pgvector image, migration 0003, model file): done 2026-12-12, released in v0.4.0 (DESIGN 10.1 "Step 4 action 1-4 results")
- [x] 3-3 `/api/agent/verify` with BYOK, server-side citation check (built 2026-12-12; live with 3-4 in v0.5.0)
- [x] 3-4 Agent page in the PWA (built 2026-12-12/13; live with 3-3 in v0.5.0, 2026-12-13)
- [x] 3-5 Eval run: accuracy and citation precision, retrieval against the whole-archive baseline (2026-12-13, `docs/EVAL.md`)
- [x] 3-6 The 3-5 proposals: whole archive in the fact-check prompt by default, retry on an unreadable reply, label fixes, English dev drafts (2026-12-13; with 3-7, the closed-world prompt line and ten English dev claims, released in v0.6.0)
- [ ] Write-up (blog post or thesis chapter)

## Phase 4: More sources

Each one needs a spike first. Fan sources bring the privacy defaults in DESIGN §5.3 into play.

- [ ] Direct `weibo_user` adapter, **first** (decided 2026-12-06): the Baidu mirror has none of her 2009–2018-11 Weibo posts. Own login, ETHICS.md
- [ ] mangou.dev 飞雪档案馆 import (only with permission)
- [ ] Tieba 厉娜吧, featured (精华) threads
- [ ] Wayback CDX + `news_site` rules for 2006–2008 media
- [ ] Encoding detection for pages that declare no charset (moved from Phase 1): build it when the first crawl run has such pages, likely old GBK news pages; measure first: count the run's pages with neither a header nor a `<meta>` charset
- [ ] Privacy defaults for fan content: pseudonymous authors, snippets only
- [ ] pg_bigm, if keyword search on the larger corpus gets slow (measure first)

## Phase 5: Extensions

- [ ] `about_period` for retrospective articles
- [ ] Reddit adapter
- [ ] Media references → optional image/video archiving
- [ ] Pack template + docs so other fandoms can deploy their own instance
- [ ] Community-contributed packs
