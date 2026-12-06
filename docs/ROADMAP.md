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
- [ ] Spike scripts (throwaway, in `scripts/spike/`):
  - [x] Baidu mirror: find the feed XHR, page through all ~273 items, record the **earliest date** and whether items carry the original Weibo id, full text of long posts, reposted content (273 items, **earliest 2018-12-07**, no Weibo id; long posts and reposts not checked; see SOURCES.md)
  - [x] Sina blog: list all ~51 posts, fetch one, record dates and encoding (51 posts, 2007-03 to 2010-03, UTF-8; see SOURCES.md)
  - [x] Ask the mangou.dev owner how far back the Baidu mirror goes, and what they found missing (2026-12-06: they replayed the page token with curl; date range not answered)
- [ ] Write findings into [SOURCES.md](SOURCES.md)
- [ ] Go / no-go per source. If the mirror has no 2009–2015 items, decide before Phase 1 whether a direct Weibo adapter moves up

## Phase 1: MVP (thin vertical slice)

Goal: search the 厉娜 demo corpus (~320 documents, all from her own accounts) from a phone.

- [ ] `models.py`, `Source` protocol, adapter registry, pack loader with validation
- [ ] Raw store, rate limiter, retries, checkpoints
- [ ] Adapters: `baidu_mirror`, `sina_blog`. Parser tests on fixtures
- [ ] Normalization: one `normalize()` for documents and queries, length-preserving (DESIGN §6), encoding detection
- [ ] DB schema + Alembic migrations; `fanchive load`
- [ ] Search: keywords AND/OR/NOT, regex (`~*`) with timeout, year/source filters, highlighted snippets
- [ ] FastAPI endpoints per DESIGN §8, OpenAPI docs
- [ ] UI layout sketch, once the search API works end to end (postponed from Phase 0, decided 2026-12-06)
- [ ] PWA: Search, Document, Sources, About; zh/en; filters in URL
- [ ] CI: lint, types, unit + integration tests, web build
- [ ] Tag `v0.1.0`

## Phase 2: Demo deployment

- [ ] Choose the VPS provider and region (discussion deferred to here)
- [ ] PWA on Cloudflare Pages / GitHub Pages / Vercel (reachable from mainland China, sometimes slow)
- [ ] API on a small VPS (HK/JP/SG): `docker-compose.prod.yml`, Caddy HTTPS, CORS for the PWA origin (DESIGN §11)
- [ ] Snapshot export/import, backup
- [ ] Rate limiting and caching
- [ ] About page: credits, ethics, takedown contact
- [ ] Tag `v0.2.0`

## Phase 3: Semantic search and fact-check agent

- [ ] pgvector + bge-m3 embeddings, hybrid ranking (RRF)
- [ ] `/api/agent/verify` with BYOK, server-side citation check
- [ ] Agent page in the PWA
- [ ] Eval set of 50–100 labeled claims; report accuracy and citation precision
- [ ] Write-up (blog post or thesis chapter)

## Phase 4: More sources

Each one needs a spike first. Fan sources bring the privacy defaults in DESIGN §5.3 into play.

- [ ] mangou.dev 飞雪档案馆 import (only with permission)
- [ ] Tieba 厉娜吧, featured (精华) threads
- [ ] Wayback CDX + `news_site` rules for 2006–2008 media
- [ ] Direct `weibo_user` adapter (if the Baidu mirror has gaps)
- [ ] Privacy defaults for fan content: pseudonymous authors, snippets only
- [ ] pg_bigm, if keyword search on the larger corpus gets slow (measure first)

## Phase 5: Extensions

- [ ] `about_period` for retrospective articles
- [ ] Reddit adapter
- [ ] Media references → optional image/video archiving
- [ ] Pack template + docs so other fandoms can deploy their own instance
- [ ] Community-contributed packs
