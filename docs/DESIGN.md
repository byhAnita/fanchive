# Fanchive: Design

Status: draft v0.2 (2026-12-06). This is the working design; update it when a decision changes.

**Demo scope (decided 2026-12-06).** The first demo uses two sources only, both 厉娜's own accounts (`role=idol`): her Weibo posts as mirrored on her Baidu homepage (~273 items), and her Sina blog (~51 posts). That makes about 320 documents. Tieba, Wayback, mangou.dev and a direct Weibo adapter come after the fact-check agent (ROADMAP Phase 4). Counts come from a single probe on 2026-12-06; see [SOURCES.md](SOURCES.md).

**Coverage of the demo (decided 2026-12-06, after the spikes).** The mirror holds only 2018-12 to 2026, the blog 2007-03 to 2010-03, so the demo has a gap from 2010 to 2018. Yuhan decided to keep the demo as is and take both accounts whole, recent posts included, and to make the direct `weibo_user` adapter the first source after the demo (ROADMAP Phase 4). The demo proves the pipeline and the search; the early-years coverage comes from the later sources.

## 1. Goals and non-goals

**Goals**

- Search an idol's early public text content across a *small, curated* set of sources.
- Users are fans who want to know the idol's life and experience, especially the early years, and often in time order (Yuhan, 2026-12-08). Browsing by year is as important as searching.
- Search modes: keywords (AND / OR), regex, year range, platform, source, credibility tier.
- zh / en PWA that works well on a phone.
- Anyone can add a new idol by writing a **source pack** (YAML), not code.
- Leave clean extension points for new platforms (Reddit, Bilibili…) and media (images, video).
- Later: hybrid semantic search and a bring-your-own-key (BYOK) fact-check agent with verified citations.

**Non-goals (for now)**

- Crawling everything on a platform. We crawl named accounts, bars and sites only.
- Recent content from sources other than the idol's own accounts. The project is about the early years (2005–2015). The demo is the exception: it takes her own two accounts whole, 2007–2026 (see Demo scope above).
- Real-time crawling. Crawling is manual and runs locally.
- Hosting media files. We store media *references* only.

## 2. Architecture

```
packs/<idol>.yaml
   ↓
fanchive crawl   (source adapters)
   ↓
data/raw/<platform>/...        raw responses, never edited
   ↓
fanchive parse   (raw → Document)
   ↓
fanchive normalize + load  →  Postgres
   ↓
fanchive snapshot export / import   (local DB → server DB)
   ↓
FastAPI  /api/...   (read-only, rate-limited, cached)
   ↓
PWA (React + Vite, zh/en)   →   BYOK agent calls (later)
```

Stage-by-stage diagrams, the search and agent request flows, and trust boundaries: [DATAFLOW.md](DATAFLOW.md).

Key principles:

1. **Raw first.** Save every response to `data/raw/` before parsing. Parsers will break when sites change; with raw files we re-parse instead of re-crawling.
2. **Idempotent and incremental.** Every document has a stable key `(platform, external_id)` and a content hash. Re-running a crawl updates rows instead of duplicating them. Crawls save checkpoints so they can resume.
3. **One database.** Postgres for everything (text, metadata, later vectors with pgvector). No separate search engine or vector DB unless measurements show we need one.
4. **Local crawl, remote serve.** Crawling happens on a developer machine with that person's own login. The server only receives a snapshot and serves read-only search.

## 3. Repository layout

Code, docs, configuration and data are kept strictly apart. **Data never goes into git.**

```
fanchive/
├── README.md                 project intro (en), links to README.zh-CN.md
├── README.zh-CN.md           project intro (zh)
├── CONTRIBUTING.md           branches, commits, PRs
├── CLAUDE.md                 context for Claude Code
├── LICENSE                   MIT
├── .gitignore
├── .env.example              copy to .env; never commit .env
├── docker-compose.yml        db + api (+ web) for local dev
├── docker-compose.prod.yml   server deployment
├── Makefile                  short aliases: make dev, make test, make lint
│
├── docs/                     all long-form docs live here
│   ├── DESIGN.md             this file
│   ├── DATAFLOW.md           data-flow diagrams, trust boundaries
│   ├── ROADMAP.md            phases and milestones
│   ├── ETHICS.md             crawling and publishing rules
│   ├── SOURCES.md            per-platform notes (endpoints, limits, quirks)
│   ├── PACKS.md              how to write a source pack
│   ├── API.md                endpoint reference (generated from OpenAPI later)
│   └── adr/                  architecture decision records
│       └── 0001-postgres-only.md
│
├── packs/                    source packs, one per idol (config, no data)
│   ├── _template.yaml
│   └── lina.yaml
│
├── backend/                  Python: crawler, pipeline, API, agent
│   ├── pyproject.toml        managed with uv
│   ├── alembic.ini
│   ├── Dockerfile
│   ├── src/fanchive/
│   │   ├── __init__.py
│   │   ├── cli.py            `fanchive crawl | parse | load | snapshot | serve`
│   │   ├── config.py         settings from env (pydantic-settings)
│   │   ├── models.py         Document, Source, MediaRef (pydantic)
│   │   ├── packs.py          load + validate source packs
│   │   ├── sources/          one module per platform (adapters)
│   │   │   ├── base.py       Source protocol, RawItem, registry
│   │   │   ├── baidu_mirror.py  Weibo posts mirrored on a Baidu homepage
│   │   │   ├── weibo.py
│   │   │   ├── tieba.py
│   │   │   ├── sina_blog.py
│   │   │   ├── news.py       generic article extractor + per-site rules
│   │   │   ├── wayback.py    Internet Archive CDX + snapshot fetch
│   │   │   ├── mangou.py     import from the mangou.dev archive (with permission)
│   │   │   └── reddit.py     stub, for later
│   │   ├── fetch/            HTTP client, rate limiter, retries, raw store
│   │   ├── normalize/        OpenCC, width, emoji codes, dates, aliases
│   │   ├── db/               SQLAlchemy models, session, migrations/
│   │   ├── search/           query parser, keyword, regex, ranking
│   │   ├── api/              FastAPI app, routers, schemas, rate limit
│   │   └── agent/            retrieval, verify, citation checker (later)
│   └── tests/
│       ├── fixtures/         saved raw responses for parser tests
│       ├── unit/
│       └── integration/      needs a test Postgres (docker)
│
├── web/                      PWA frontend
│   ├── package.json
│   ├── vite.config.ts
│   ├── Dockerfile
│   ├── public/               manifest, icons
│   └── src/
│       ├── i18n/             zh.json, en.json
│       ├── api/              typed client for /api
│       ├── pages/            Search, Document, About, Agent (later)
│       └── components/
│
├── scripts/                  one-off ops scripts (deploy, backup)
├── .github/
│   ├── workflows/
│   │   ├── ci.yml            lint + test + build on every PR
│   │   └── release.yml       build + push images on tags from main
│   ├── PULL_REQUEST_TEMPLATE.md
│   └── ISSUE_TEMPLATE/
│
└── data/                     git-ignored, local only
    ├── raw/                  raw responses by platform/pack key/run (5.5)
    ├── snapshots/            exported DB snapshots
    └── cookies/              login cookies, never shared
```

Rules:

- `docs/` holds long-form docs. Short README files inside folders are fine but should link to `docs/`.
- `packs/` holds configuration only. A pack never contains crawled content.
- `backend/tests/fixtures/` may contain **small, trimmed** raw samples for tests. Strip ordinary users' names from them.
- `data/` and `.env` are git-ignored. CI checks that nothing under `data/` is tracked.

## 4. Data model

### 4.1 Document

One row per piece of text: a Weibo post, a Tieba thread opener, one Tieba reply, a blog post, an article.

| Field | Type | Notes |
|---|---|---|
| `id` | uuid | internal |
| `platform` | text | `weibo`, `tieba`, `sina_blog`, `news`, `wayback`, `reddit`… |
| `source_key` | text | e.g. `weibo:<uid>`, `tieba:厉娜`, `news:ent.sina.com.cn` |
| `external_id` | text | the id the crawled site gives the item; unique with `source_key` (4.3) |
| `url` | text | original URL |
| `archive_url` | text? | Wayback snapshot, if any |
| `via` | text? | mirror the content was collected through, e.g. `baidu_mirror`; null when fetched from the platform itself |
| `origin_id` | text? | the original platform's id when a mirror exposes it (e.g. Weibo `mid`), so a later direct crawl can deduplicate |
| `parent_id` | uuid? | reply → thread, repost → original (column added when first needed, 4.3) |
| `thread_id` | uuid? | top of the thread (likewise) |
| `author_name` | text? | shown only for public roles (see 5.3) |
| `author_hash` | text? | salted hash for ordinary users |
| `role` | enum | `idol`, `official`, `fanclub`, `media`, `fan`, `unknown` (from source) |
| `is_featured` | bool | Tieba 精华, curated archive pick |
| `curated_by` | text? | e.g. `mangou` |
| `engagement` | jsonb | likes, replies, reposts at fetch time |
| `title` | text? | |
| `title_norm` | text? | `normalize(title)`, null when `title` is; used for search (§7, migration 0002) |
| `text` | text | cleaned original text |
| `text_norm` | text | simplified Chinese, half-width, lower-case; used for search |
| `lang` | text | `zh`, `en`… |
| `published_at` | timestamptz | stored in UTC |
| `date_precision` | enum | `exact`, `day`, `month`, `year`, `unknown` |
| `about_period` | daterange? | the period the text is *about* (later; for retrospectives; column added then) |
| `entities` | text[] | canonical idol ids mentioned, e.g. `{lina, xufei}` |
| `media` | jsonb | list of `MediaRef`; reserved for images/video |
| `raw_path` | text | pointer into `data/raw/` |
| `content_hash` | text | sha256 of `text_norm` |
| `fetched_at` | timestamptz | |
| `parser_version` | text | so we know what to re-parse |

`MediaRef`: `{ "type": "image"|"video"|"audio"|"emoticon", "url": "...", "archive_url": null, "local_path": null, "caption": null }`. `emoticon` (added 2026-12-09, §9.2 7a): a platform's inline smiley picture, kept so the post can be shown as written, but never counted as a photo.

The pydantic `Document` in `models.py` is what `parse()` returns, so it holds only what a parser can know (decided 2026-12-06, Phase 1 step 1):

- No `id`, `parent_id` or `thread_id`: the database assigns them at load time. Links between documents arrive with the first threaded source (Tieba, Phase 4); until then no demo document has a parent.
- No `about_period` yet (later, see above).
- `text_norm` and `content_hash` are derived from `text` by the one `normalize()` (step 2), never set by an adapter.
- `published_at` and `fetched_at` must be timezone-aware; the model converts them to UTC and rejects naive times.
- `text` may be empty: a post that is only images (the blog's 《忘》) keeps its title and its `media`.

### 4.2 Other tables

Decided 2026-12-06 (Phase 1 step 4).

- `sources`: one row per source that has been loaded. Primary key `source_key` (e.g. `sina_blog:1282376182`); `pack`, `key` (unique together), `type`, `platform`, `role`, `name` (jsonb, `{zh, en}`). Only an adapter knows a source's `platform` and `source_key`, so a pack entry whose type has no adapter yet (Tieba, Wayback) has no row. `documents.source_key` references it. Known limit: one `source_key` belongs to one pack entry, so two packs cannot share a source yet.
- `crawl_runs`: one row per run folder that `load` read. Primary key (`source_key`, `run_id`); `raw_dir` (relative to `data/raw/`), `started_at`, `finished_at`, `crawl_counts` (from `finished.json`), `loaded_at`, `load_counts` (inserted, updated, unchanged, out of range). `crawl` itself stays file-only and works without Postgres: the run folder's manifest is the crawl record and the checkpoint (5.5); this table records which run is in the database. It stays on the developer machine (not in snapshots, DATAFLOW §5).
- `aliases`: primary key (`pack`, `entity_id`, `lang`, `alias`). `load` replaces a pack's rows with the pack's current `entities`.

### 4.3 Schema rules and `fanchive load`

- **Migrations.** Alembic, files in `backend/src/fanchive/db/migrations/`, written by hand and reviewed as SQL (`alembic upgrade head --sql`) before the first apply. The SQLAlchemy models in `db/tables.py` must match the migrations; an integration test compares them on a migrated database.
- **Unique key `(source_key, external_id)`**, not `(platform, external_id)`: the mirror's ids are Baidu `feed_id`s and a later direct crawl's are Weibo `mid`s, both under `platform=weibo`. Two id systems in one unique key could collide and the upsert would overwrite a different post without an error. A post seen through two sources is two rows, linked later through `origin_id`.
- **Closed value sets** (`role`, `date_precision`) are `text` with a named `CHECK` constraint, not Postgres `ENUM` types: a check is replaced in one migration, while an enum value cannot be removed or renamed easily.
- **Columns only when used.** `parent_id`, `thread_id` and `about_period` (4.1) arrive with the migration of the step that first fills them (threads or reposts), so no column sits empty and unexplained.
- **Ids.** `documents.id` is a uuid made by Postgres (`gen_random_uuid()`, built in since 13).
- **`CHECK (char_length(text_norm) = char_length(text))`**: the length rule of §6, enforced on every stored row (Postgres counts code points, like Python).
- **The same rule for titles** (migration 0002): `(title IS NULL) = (title_norm IS NULL) AND (title IS NULL OR char_length(title_norm) = char_length(title))`. The first half matters: a CHECK passes when its expression is NULL, so `char_length(title_norm) = char_length(title)` alone would accept a title with no `title_norm`.
- **0002 fills `title_norm` for rows already stored**, in Python with `normalize()`, before it adds the CHECK. That makes this one migration depend on today's `normalize()`, which 0001 avoids for its value lists; it is acceptable here because `title_norm` is derived (§6) and every `load` writes it again from the current code. On a fresh database there is nothing to fill, so `alembic upgrade head --sql` prints no fill step.
- **Indexes now:** the unique key, and B-tree on `published_at`, `platform`, `role` (§7; `source_key` is the unique key's first column).
- **`fanchive load --pack PATH --source KEY [--run RUN_ID] [--data-dir DIR]`** reads the newest finished run of that source (or the one named; an unfinished run is refused), parses every saved 200 response with the adapter's `parse()`, and writes in **one transaction**: the source's `sources` row, the pack's `aliases`, the documents, the `crawl_runs` row. A failure leaves the database as it was. The source must be enabled and have an adapter, as for `crawl`. A newer unfinished run is passed over with a log line, so a crawl in progress never blocks a load of the last good one.
- **Before the transaction.** Every response is parsed first; a `ParseError`, a document whose `source_key` is not the source's, or two documents with the same `external_id` in one run stop the load before the database is touched. (Postgres refuses one `INSERT ... ON CONFLICT DO UPDATE` that touches a row twice, and a run should never hold one post twice.)
- **Connection.** `DATABASE_URL` from the environment (`.env.example`), with a 10 s connect timeout. Use `127.0.0.1`, not `localhost`: on Windows with Docker Desktop, `localhost` tries IPv6 `::1` first and that attempt hangs with no error (measured 2026-12-06: 5.03 s to fall back with a 5 s timeout, forever without one; 0.03 s via `127.0.0.1`).
  The engine tests a pooled connection before handing it out (`pool_pre_ping`, one `SELECT 1` round trip). Without it, the first search after a database restart reused a connection Postgres had closed and answered 503 (seen on the server, 2026-12-12, after the pgvector image swap: `AdminShutdown`). An integration test closes every connection from the database side and then expects the same engine to answer.
- **Tests against Postgres** (`tests/integration/`) run only when `TEST_DATABASE_URL` is set, and refuse a database whose name does not end in `_test`: they drop and rebuild the schema through the migrations. CI sets `REQUIRE_TEST_DATABASE=1`, which turns that skip into a failure: a CI run whose database URL went missing goes red instead of passing with the database tests skipped.
- **Range.** A document whose `published_at` date (Asia/Shanghai) is outside the pack's `range` is not loaded; it is counted as out of range.
- **Upsert.** `text_norm = normalize(text)`, `content_hash = sha256(text_norm)`. `INSERT ... ON CONFLICT (source_key, external_id) DO UPDATE ... WHERE` the stored row differs from the new one in any column except `fetched_at` and `raw_path`. So a reload of the same run writes nothing, and a row that is written changes as a whole. The comparison covers more than `content_hash`: a new title, new media, new engagement counts or a new `parser_version` is a change too. An unchanged row keeps the `raw_path` and `fetched_at` of the run that first had this content. Counts come from `RETURNING (xmax = 0)`: true for an inserted row, false for an updated one; rows the `WHERE` skipped return nothing.
- **Nothing is deleted.** A post missing from a newer run (deleted on the site) stays in the database.

## 5. Sources and credibility

### 5.1 Source adapter interface

```python
class Source(Protocol):
    type: ClassVar[str]                        # name used in packs, e.g. "baidu_mirror"
    platform: ClassVar[str]                    # stored on documents, e.g. "weibo"
    parser_version: ClassVar[str]              # bump when parse() output changes
    config_model: ClassVar[type[SourceConfig]] # validates this type's pack entry

    def __init__(self, cfg: SourceConfig) -> None: ...

    @property
    def source_key(self) -> str: ...           # e.g. "sina_blog:1282376182"

    def iter_raw(self, ctx: CrawlContext) -> Iterator[RawItem]:
        """Fetch and yield raw responses, every request through ctx.get(), which
        rate-limits, retries, saves to data/raw/ and replays on resume (5.5)."""

    def parse(self, raw: RawItem) -> list[Document]:
        """Pure function: raw → documents. No network. Unit-tested on fixtures."""
```

The crawl context goes to `iter_raw()`, not to the constructor (changed 2026-12-06), so `fanchive parse` can build an adapter from the pack alone and re-parse `data/raw/` with no network. A `RawItem` carries the URL, a `kind` the adapter set when fetching (e.g. `list`, `post`), the body bytes, the `Content-Type` header, `fetched_at` and `raw_path`. Pages that only lead to other pages (a list page) give no documents; the adapter reads them with its own pure helper (e.g. `sina_blog.parse_list()`). Where a list response carries the posts themselves (the Baidu mirror, 5.4), `parse()` of it gives them.

Adapters register themselves under a `type` name used in packs (`baidu_mirror`, `weibo_user`, `tieba_bar`, `sina_blog`, `news_site`, `wayback`, `mangou_import`, `reddit_sub`). A new platform is a new module plus fixtures and tests; nothing else changes.

### 5.5 Fetching and crawl runs (`fetch/`, `fanchive crawl`)

Decided 2026-12-06 (Phase 1 step 3).

- **One request path.** Adapters never open their own HTTP client. They call `ctx.get(url, kind=..., name=...)`, which returns a `RawItem`. Behind it: rate limiter, retries, raw store, resume.
- **Rate limit.** At least `CRAWL_MIN_DELAY_SECONDS` between the starts of two requests, retries included. The floor is 3 s in code: a higher setting slows the crawl, a lower one is refused (ETHICS: never raise crawl rates). One crawl runs one source, one request at a time.
- **Retries.** Retried with waits of 10, 30 and 90 s (4 attempts): connection errors and timeouts, HTTP 429, 500, 502, 503, 504. A `Retry-After` in seconds replaces the wait when it is longer; one above 300 s stops the crawl. 404 and 410 raise `NotFound`, are recorded, and are not retried: the adapter decides whether that item can be skipped (a deleted post) or not (a list page). Any other non-2xx status (401, 403, ...) stops the crawl at once: it may be a block. No jitter: one client, one request at a time, so there is no crowd of retries to spread out.
- **Identity.** User agent `fanchive/<version> (+https://github.com/byhAnita/fanchive)`, redirects followed (the blog sends `http://` to `https://`), timeout 30 s. An adapter may add headers to one request (`ctx.get(..., headers=)`; the Baidu mirror sends `Referer` and `Cookie`), but never `User-Agent`: the fetcher refuses it.
- **No cookie jar** (step 5b). The client stores no cookie from a response. A cookie a source needs is sent by its adapter, from the run's saved responses: on resume those come from disk, where no `Set-Cookie` was applied, so a jar would make a fresh run and a resumed one send different requests.
- **Raw store layout.** `data/raw/<platform>/<pack key>/<run id>/`, run id = UTC start time `YYYYMMDDTHHMMSSZ`. The pack key, not `source_key`, names the folder, because `source_key` contains `:`, which Windows forbids in file names. In each run folder: one file per response, named by the adapter (`list_1.html`, `post_<id>.html`; letters, digits, `.`, `_`, `-` only), and `manifest.jsonl`, one line per request: `url`, `final_url`, `kind`, `file`, `status`, `content_type`, `fetched_at`, `sha256`. The body is written first (to a temporary name, then renamed), the manifest line after it, so a line never points at a missing or partial file. A 404 gets a line with `file: null`. `finished.json` (end time, counts) marks a run complete. `raw_path` on a `RawItem` is relative to `data/raw/`, with `/` separators.
- **Checkpoint = the run's manifest.** On resume, `ctx.get()` serves any URL the manifest already holds from disk, and fetches only the rest. The adapter re-runs its loop from the start, re-reading list pages (or cursors, for the Baidu mirror) from disk, so it needs no checkpoint code of its own. A run is one consistent snapshot: on resume, list pages are not fetched again. `fanchive crawl` resumes the newest unfinished run of that source; `--new-run` starts a fresh one. When `crawl_runs` exists (step 4) it records the run folder.
- **`since` / `until`** are left out of `iter_raw()` until a source needs incremental crawls (`weibo_user`, Phase 4). Both demo accounts are crawled whole (blog: 53 requests; mirror: 28), and the pack's `range` applies at load time.
- **Packs.** `packs.py` reads YAML with `yaml.safe_load` (plain data only; never `yaml.load`, which can build arbitrary Python objects) and validates with pydantic. A source whose `type` has an adapter is validated by that adapter's config model (`extra="forbid"`: a misspelled key is an error). A source whose `type` has no adapter yet (e.g. `tieba_bar`) is checked for the common fields only, and `crawl` refuses it. Source keys must be unique within a pack.
- **Command.** `fanchive crawl --pack PATH --source KEY [--data-dir DIR] [--new-run]`. `--data-dir` defaults to `$DATA_DIR`; with neither, the command stops (no guessed path). Exit 0 when the run finishes, 1 when it stops; the message says to rerun the same command to resume.

### 5.2 Credibility: two separate ideas

1. **Who posted it** (`role`, set per source in the pack):
   `idol` (the idol's own accounts; UI label 本人 / "Idol (official)") → `official` (studio, company) → `fanclub` (official fan club) → `media` → `fan`. A first-person post is the strongest evidence of what the idol said, though not of what happened.
2. **Quality signals** (per document): `is_featured` (Tieba 精华, curated archive), `curated_by`, `engagement`.

Where it is used:

- **Filter**: "idol only", "idol + official", "featured only".
- **Ranking**: boost by role and featured flag (weights in config).
- **Agent**: weigh evidence and say so, e.g. "only fan posts say this; neither the idol nor an official source confirms it".

Cautions, also shown to users:

- Credible does not mean true. Official posts can be PR; a fan's on-site report from 2006 may be the only record of an event. Show the tier as a **label**; never hide lower tiers by default.
- Split media into **reporting from the time** and **retrospective pieces** (e.g. the wave of 2026 考古 articles about 2006). The year filter handles most of this; `about_period` handles the rest later.

### 5.3 Privacy defaults (public deployment)

- `author_name` is shown for `idol`, `official`, `fanclub` and `media` roles only. Ordinary fans are shown as a stable pseudonym derived from `author_hash`.
- Public results show a snippet plus a link to the original or archived page. Full text is shown for idol, official and featured content.
- A takedown contact is listed on the About page.
- A salted hash of a username is **pseudonymised**, not anonymous: under GDPR it is still personal data. Keep `AUTHOR_HASH_SALT` stable (changing it changes every pseudonym) and secret.
- **Known inconsistency (2026-12-12):** the fact-check (§10.1, 3-3/3-4) sends the full text of retrieved posts to the provider and returns quotes and previews without these rules. Harmless while every source is `idol`; before the first fan source in Phase 4, the agent must apply the snippet and pseudonym rules too.
- The demo has `idol` sources only, so these rules first matter in Phase 4. Do not collect comments in the demo. Text a mirrored post *reposts* from another user is that user's content: store it with `role=unknown` and apply the fan rules to it.

See [ETHICS.md](ETHICS.md).

### 5.4 Platform notes (summary; details go in SOURCES.md)

- **Baidu homepage mirror** (demo source): Baidu publishes 厉娜's Weibo posts on her Baidu homepage. The mangou.dev developer used it as their Weibo source. No login is needed, and the page is a single-page app that loads its feed through an XHR call. Open questions for the spike: how far back it goes, whether long posts are complete, and whether it exposes the Weibo `mid`. Store these items as `platform=weibo`, `via=baidu_mirror`.
  - **Parsing (decided 2026-12-07, Phase 1 step 5; facts in SOURCES.md).** The posts are in the list responses themselves (JSONP), so `parse()` of a `list` gives one document per item; the `home` page gives none. `source_key` = `baidu_mirror:<uk>`; `external_id` = the item's `feed_id`; `url` = the item's own Baidu page; `origin_id` stays null (no Weibo `mid` in the items); `title` null (Weibo posts have none); `published_at` from `dynamic_ctime` (Unix seconds, so no time zone to guess), `date_precision=exact`; `engagement` empty (the items carry no counts); `author_name` from `display_name` when the item has it.
  - **Text** = `origin_title` for a `dynamic` item (the whole post; `title` is a display copy cut at about 148 characters, so a `dynamic` without `origin_title` is refused), `title` for `video` and `mainSmallVideo` items (the only text they have); whitespace stripped at both ends only.
  - **Media**: posted images (`img_origin`, else `src`); for a video post, the video only (`.mp4` URL) and not its cover frames. URLs stored as found, `?token=` included.
  - **Links behind `[网页链接]`** (`target[]` entries of type `link`) are not stored yet: no `Document` field holds them, and the 8 in the demo all point to music platforms. The placeholder stays in `text` (blank in `text_norm`, §6). To add them: a field, then a re-parse from `data/raw/` with a new `parser_version`.
  - **Crawling (decided 2026-12-07 by Yuhan, option A of SOURCES.md "Probe 2026-12-07"; Phase 1 step 5b).** The crawler keeps its own user agent (§5.5). With it, Baidu's home page leaves out the main tab's URL a phone browser gets, so the pack entry carries two values copied once from the browser page of 2026-12-06: `browser_tab_url` (the main tab's URL, with its `params` profile blob) and `browser_page_version` (the page's `data-version`, sent as `otherext=h5_<version>`). The tab URL's `uk` must equal the entry's `uk`. A run fetches (1) the `home` page and reads the visitor token from `runtime.staticMap.timestamp`; (2) list pages: the tab URL's query with `format=jsonp`, `otherext`, `Tenger-Mhor=<token>`, `sid=`, `timeout=5000`, `ext={"uk":...,"lastcontent_nid":""}`, `callback=callback`, then the previous page's cursor; headers `Referer: <home URL>` and `Cookie: Hmery-Time=<token>`; until `hasMore` is 0.
  - **The token comes from the run's saved home page**, never from a cookie jar. On resume the home page is replayed from disk, so a resumed run sends the same token and the same URLs, and the list pages it already has replay too. The HTTP client keeps no cookies at all (§5.5), so a fresh run and a resumed run send identical requests, and a test of a fresh run catches a forgotten cookie.
  - **A refused list call** (`foe`, no `list`) raises `Refused`, a `ParseError`. Its response is already saved in the run, so resuming would replay the refusal: the CLI says to start a new run (`--new-run`). A resumed run whose token has expired ends here. If a new run is refused too, stop (ETHICS.md): the server may be asking for a bot check. If Baidu changes its page and the copied values stop working, the same happens; copy them again from a browser visit (SOURCES.md).
  - **A cursor that leads back to a page already requested** in the run stops the crawl (`ParseError`): `ctx.get()` would replay that page from disk and loop with no request at all.
  - **Refused, so the crawl stops** (`ParseError`): a body that is not `callback(...)` JSONP (Baidu's HTML "迷路了" page), an `errno` other than `"0"`, a `data` without `list` (what a refused call returns, with `foe.is_need_foe`; raised as `Refused`), an `itemType` other than `dynamic`, `video`, `mainSmallVideo`, an item missing a field the parser reads (the message names its `feed_id`).
- **Sina blog** (demo source): `nana223`, uid `1282376182`, ~51 posts.
- **Tieba**: in 2019 posts from before 2017 were hidden and later mostly restored, bar by bar. Verify what still exists. Start with the featured (精华) section only.
- **Weibo**: needs your own logged-in cookie; strict rate limits; some accounts deleted or hid old posts. Weibo starts in late 2009, so 2005–2009 content lives elsewhere.
- **Sina blog**: the main personal channel for 2006-era celebrities.
- **News sites**: many old article URLs are dead. Use the Wayback Machine CDX API to find snapshots.
- **mangou.dev 飞雪档案馆**: a curated archive of Weibo, featured Tieba posts and the Sina blog. Use only with the owner's permission, with credit, and import only the 厉娜 part for the demo.
- **MediaCrawler** (NanmiCoder) supports Weibo and Tieba but uses a non-commercial learning license. Do not copy its code into this MIT repo. Reading it for ideas is fine.

## 6. Normalization

- Traditional → Simplified with OpenCC for `text_norm` (keep the original in `text`), **one character at a time**: each character is converted alone with the official `opencc` package's `t2s` config and the result kept only if it is one character. Phrase rules never apply, so 乾隆 becomes 干隆 in `text_norm`; the query 乾隆 becomes 干隆 too, so matching stays consistent, and a query 干 also hits 乾隆 (accepted false positive). Probed 2026-12-06 with `opencc` 1.4.2: 5,118 of the ~100k CJK code points change, none to more than one character.
- Per character, in this order: NFKC (full-width → half-width, U+3000 → space, compatibility ideographs → unified ones), t2s, case-fold, every whitespace character (newline included) → one ASCII space. Whitespace is **not collapsed**: collapsing changes length. A mapping that would turn one character into several (`ﬁ` → `fi`, `ß` → `ss`) is skipped and the character stays.
- Emoji codes like `[哈哈]`: keep in `text`, replace with spaces in `text_norm`. A code is `[` + 1 to 8 CJK characters or ASCII letters and digits, not all digits, + `]`, matched after folding. Seen in the mirror spike: 13 emoji codes (`[心]`, `[笑哭]`, `[haha]`, …) and Baidu's link placeholders `[网页链接]`, `[网页链接1]`, which are not her words either. Not matched: `[18]`, `[2007]`. Cost: a real bracketed word (a Sina repost title's `[转载]`, if the blog has one: **unverified**, only 2 posts were saved) is blanked from search too.
- Dates: parse relative times ("3天前", "刚刚", "12-25" without a year) against `fetched_at` in Asia/Shanghai; store UTC; set `date_precision`.
- Aliases: each pack defines entities and aliases (stored in `aliases`, 4.2). Queries do **not** expand them on their own (7.5): a nickname can be an ordinary word too.

Rules that keep search and display consistent:

- **One `normalize()` for documents and queries.** A query typed in traditional characters must hit simplified text. Test the two paths together.
- **Length-preserving.** `len(text_norm) == len(text)`, character for character, so a match offset in `text_norm` is also the highlight offset in `text`. That means character-level t2s only (no OpenCC phrase conversion, which can change length), width folding, and lower-case, and emoji codes like `[哈哈]` are **replaced with spaces, not deleted**. If a conversion ever breaks this, keep an offset map instead; never highlight with a shifted offset.
- **Offsets count code points.** Python `str` and Postgres `length()` on UTF-8 count code points; JavaScript strings count UTF-16 units, and an emoji outside the BMP (61 of them in the mirror spike, e.g. 🐱) is two units. The API sends code-point offsets; the PWA converts (`Array.from(text)`) before slicing.
- **`text_norm` is derived.** It is a pure function of `text`, `normalize()` and the pinned OpenCC version, so `load` recomputes it; a change to any of the three means recomputing every row, not migrating stored values.
- **Never lower-case a regex.** `\D` would become `\d`. Run regex with Postgres `~*` (case-insensitive) and apply only the per-character t2s (`simplify()`) to the pattern.
- **Detect encoding before parsing.** Old Chinese pages are often GBK/GB2312. Use the HTTP header, then `<meta charset>`, then detection; never assume UTF-8.

## 7. Search

Expected size: about 320 documents for the demo; tens of thousands once Tieba featured threads arrive (Phase 4); up to a few hundred thousand with the full bar. All of that is small for Postgres. A sequential scan is fine for the demo; measure before adding any index for text.

Phase 1 step 6a (Yuhan's OK 2026-12-07, with title search and without alias expansion, 7.5) builds the search core and a `fanchive search` command; the HTTP API (§8) is step 6b.

### 7.1 Query

`SearchQuery` (pydantic, `search/query.py`); the UI builds it, the API takes it as structured params, never a query language to parse.

- `all` (AND), `any` (OR), `not`: lists of terms. At most 10 terms per list, each at most 50 code points.
- `regex`: one pattern, at most 200 code points (Postgres `~*`, POSIX syntax; documented in the UI).
- `from`, `to`: calendar years in Asia/Shanghai, inclusive. A post at 2010-01-01 00:30 Shanghai time (2009-12-31 UTC) is in 2010.
- `platform`, `source` (`source_key`), `role`, `lang`: lists; values inside one list are OR, the lists are AND.
- `sort`: `newest` (default) or `oldest`. `page` from 1, `page_size` 1 to 50 (default 20).
- Each term is trimmed and passed through `normalize()` (§6). A term that is only spaces afterwards (`[心]` is an emoji code, so it folds to spaces) is refused with a message, never dropped in silence: dropping it would widen the query.
- A query with no term and no regex is allowed: it lists by filters, e.g. everything from 2008.
- `featured` waits for a source that has featured items; no demo row has one.

### 7.2 Execution

- One SQL statement (SQLAlchemy Core), every user value a bound parameter.
- **Filters first** (dates, platform, source, role, lang), then the match on `title_norm` or `text_norm`.
- **Keywords: `strpos(text_norm, :term) > 0`**, not `LIKE`: a term is literal, so `%`, `_` and `\` in it mean themselves with nothing to escape. `all` terms AND, `any` terms one OR group, each `not` term AND NOT. A term matches a document when it is in the title or the text; a `not` term excludes it when it is in either.
- **NULL titles.** Most documents have no title. Keyword tests use `coalesce(title_norm, '')`: without it, `NOT (in text OR in title)` is `NOT (false OR NULL)`, which is NULL, and a `not` term would drop every untitled document. The regex test uses `title_norm` as it is: `coalesce` would let `^$` match the empty title of every untitled row, and a NULL inside a positive OR is harmless.
- **Regex: `text_norm ~* :pattern`**, the pattern through `simplify()` only (§6). Because it runs on `text_norm`, a newline is a space, full width is half width and emoji codes are spaces; the UI help says so. An invalid pattern (Postgres error 2201B) becomes a `BadQuery` with Postgres's message, even when the filters leave no rows: Postgres 16 compiles the pattern while planning (probed on an empty table, literal and prepared; a test pins it, so no separate check is needed).
- **Timeout.** Every search runs in its own transaction with `SET LOCAL statement_timeout = '2s'`, keywords too; a cancelled statement (57014) becomes `SearchTimeout`. One rule for every query is simpler than deciding which ones are risky.
- **Order**: `published_at` then `id` (newest or oldest first), so pages never overlap. `count(*) OVER ()` gives the total in the same statement. Offset pagination; keyset only if a measurement asks for it.
- **A page past the end** returns no rows, so the window count is gone with them; then one `count(*)` with the same conditions gives the total, instead of reporting 0 results for a query that has some.
- **Ranking** (role weight, featured boost, recency) waits for a second role or a featured source: every demo row is `idol` and none is featured, so a ranking would sort by date anyway, and a weight nobody can observe cannot be checked.
- **What is matched**: `title_norm` and `text_norm` (7.5).

### 7.3 Highlights and snippet

- **Keyword positions**: every occurrence of every `all` and `any` term in `text_norm`, found with Python's `str.find` on the row's `text_norm`. A literal substring search counts the same code points in both places, so it gives what `strpos` gives; the rule that the engine which matched computes the position (DATAFLOW §3) is about regex, where Python's `re` and Postgres's ARE differ.
- **Regex position**: the first match only, in the title and in the text separately, from Postgres: start `regexp_instr(text_norm, p, 1, 1, 0, 'i')`, end `regexp_instr(text_norm, p, 1, 1, 1, 'i')` (both 1-based, Postgres 15+). A zero-length match (`^`) gives no highlight.
- **Snippet**: a window of 80 code points of `text`, starting 20 before the first hit (or at 0), cut at the same offsets as `text_norm` (§6 length rule). Hits that overlap or touch are merged; hits outside the window are not shown.
- **Segments, not offsets** (DATAFLOW §3): `[{"text": "...", "hit": false}, {"text": "厉娜", "hit": true}, ...]`, plus `cut_before` and `cut_after` flags; the PWA draws the ellipsis, so no `…` is added to her text.
- **Title**: titles are short (the blog's longest is under 30 code points), so the whole title is sent as segments, with no window and no cut flags. `null` for a document without a title.
- A document with empty `text` (photo posts) has no snippet segments; its title and media carry the result.
- The window counts code points, so it can cut an emoji made of several code points (a flag, a ZWJ sequence) in two; none is in the demo, and the PWA can widen the cut later.

### 7.4 Result and code

- `search(engine, query) -> SearchPage` (`search/service.py`): `total`, `page`, `page_size`, `results`. A result: `id`, `title` (segments or null), `snippet`, `published_at`, `date_precision`, `platform`, `source_key`, `role`, `url`, `archive_url`. Source names: the PWA maps `source_key` through `/api/sources` (8.2).
- Files: `search/query.py`, `search/sql.py`, `search/snippet.py` (pure, no database), `search/service.py`.
- `fanchive search --all 厉娜 --from 2008 [--any ...] [--not ...] [--regex ...] [--source ...] [--page N]` prints one line per result with hits shown as `[[...]]`: search on the real dev database before the API exists.
- Tests: unit tests for the query rules and the snippet (an emoji outside the BMP before a hit; merging; window edges); integration tests on `fanchive_test` for traditional query → simplified text, a literal `%`, AND/OR/NOT, `\D` left as it is, an invalid pattern, the timeout, the Shanghai year boundary, stable pages, a title-only hit, a `not` term on untitled documents, a page past the end.

### 7.5 Decided (Yuhan, 2026-12-07)

1. **Titles are searched.** Only blog posts have one (51 of 325), and 8 of them are photo posts with empty text: without the title, 《忘》 is found by nothing but a filter. Migration 0002 adds `title_norm` (4.1, 4.3): `normalize(title)`, null exactly when `title` is null, same length as `title`.
2. **No alias expansion in 6a.** The pack's nicknames are marked unconfirmed, and 小雪 is also a solar term she wrote about ("小雪在小雪唱了首歌"): expanding 厉娜 to 小雪 would return that post for the wrong reason, and every post about the weather. Later: an explicit option, with the aliases from `/api/entities`.

Later (Phase 3): embeddings in pgvector, hybrid ranking with reciprocal rank fusion; the model is chosen by measurement (plan: §10.1). Add **pg_bigm** if keyword search gets slow: Chinese names are often 2 characters, which pg_trgm handles poorly, and pg_bigm is not in the stock Postgres image, so it needs a custom image and an ADR.

## 8. API (MVP)

```
GET  /api/health
GET  /api/search          SearchQuery (§7.1) as query parameters
GET  /api/documents/{id}  one document, privacy rules applied (§5.3); thread context once threads exist
GET  /api/sources         loaded sources: name, role, counts, coverage per year
GET  /api/entities        later, with alias expansion (§7.5)
POST /api/agent/verify    a claim checked against the archive with the visitor's key (§10.1, 3-3)
```

Read-only, CORS limited to the PWA origin, cache headers on results; rate-limited per IP from Phase 2 (8.3).

Phase 1 step 6b, **decided 2026-12-07 (Yuhan's OK)**, including: `/api/entities` deferred, privacy rules (§5.3) in the document endpoint now, rate limiting in Phase 2, the new dependencies `fastapi` and `uvicorn`, and the `.env.example` rename to `SEARCH_TIMEOUT_MS`. **Built 2026-12-07**; what the build changed is marked *(build)*.

### 8.1 Requests and errors

- **The query string is `SearchQuery` itself**: `Annotated[SearchQuery, Query()]` (FastAPI query-parameter models; probed on FastAPI 0.165.2, 2026-12-07). Lists are repeated parameters (`all=厉娜&all=北京`), names are the aliases (`all`, `any`, `not`, `from`, `to`), limits and messages are the ones the CLI already uses. One model, so the rules are written once.
- **An unknown parameter is refused (422)**, through `extra="forbid"` (probed): a typo such as `?al=厉娜` would otherwise be ignored and list every document, the same widening §7.1 refuses for empty terms.
- **Error shape.** Every refused query is 422 in FastAPI's shape, `{"detail": [{"loc": ["query", "regex"], "msg": "...", "type": "..."}]}`. A `BadQuery` from Postgres gets the same shape (`loc` `["query", "regex"]`, `type` `bad_regex`, Postgres's message), so the PWA shows every query error one way, next to its field. `SearchTimeout` is 503 with `{"detail": "...", "type": "search_timeout"}` (`type` added 2026-12-09, §9.2 7a). An unknown document id is 404; a malformed one is 422.
- *(build)* **A database that does not answer is 503** on every endpoint, `{"detail": "the database does not answer", "type": "database_unavailable"}`, through one handler for SQLAlchemy's `OperationalError`; the driver's message goes to the log, not to the client. Health uses the same handler instead of its own `try`.

### 8.2 Responses

- **Explicit response models only** (DATAFLOW §5): a new column is never sent until a model names it.
- **Search**: `SearchPage` (§7.4), each result with `image_count` and `video_count` (7a). Source names are not joined into each result: the PWA loads `/api/sources` once (the filter sheet needs it anyway) and maps `source_key` to a name.
- **Document**: `id`, `title`, `text`, `published_at`, `date_precision`, `platform`, `source_key`, `role`, `lang`, `url`, `archive_url`, `via`, `is_featured`, `author_name`, `media`, and (7a) `prev_id`, `next_id`. Never sent: `text_norm`, `title_norm`, `author_hash`, `raw_path`, `content_hash`, `parser_version`, `fetched_at`, `engagement` (no screen uses it yet).
- **Privacy (§5.3) in the document endpoint**, from the start, because the API is the boundary that applies it: `author_name` only for `idol`, `official`, `fanclub` and `media`; full `text` only for `idol` and `official` or a featured document, otherwise `text` is null and `text_withheld` is true (the search snippet and the original link remain). Every demo row is `idol`, so tests insert made-up `fan` and `media` rows in `fanchive_test`. *(build)* The fan pseudonym of §5.3 is not sent yet: until the first fan source (Phase 4) a fan's `author_name` is just null.
- **Sources**: `source_key`, `name` (`{zh, en}`), `platform`, `role`, `documents`, `first`, `last` (dates), `years` (`[{year, documents}]`, Asia/Shanghai calendar years, as the search filter counts them). Only sources that have been loaded (4.2).
- **Health**: `{"status": "ok"}` after a `select 1`; 503 when the database does not answer.
- **Guard test, derived, not listed**: walk the generated OpenAPI schema and fail if any response model has a field from the "never sent" list. A new endpoint is checked without editing the test.

### 8.3 Server

- **Synchronous endpoints** (`def`, not `async def`). `search()` and the engine are synchronous; FastAPI runs `def` endpoints in a worker thread pool, and the 2 s statement timeout bounds each request. An async driver would mean a second engine and a second path for the same queries; measure before.
- **`create_app(engine)`** builds the app; tests pass the test engine and call it through FastAPI's `TestClient`. **`fanchive serve [--host 127.0.0.1] [--port 8000]`** makes the engine from `DATABASE_URL` and runs uvicorn.
- **Settings from the environment**, read in one function (`api/settings.py`; *(build)* `DATABASE_URL` keeps going through `database_url()` like every other command): `API_CORS_ORIGINS` (comma-separated; unset means no cross-origin access; `*` is refused; *(build)* so is an origin with a path or a trailing slash, because a browser's `Origin` header never has one and CORS would fail with no error on the server), `SEARCH_TIMEOUT_MS` (default 2000; renamed in `.env.example` from `SEARCH_REGEX_TIMEOUT_MS`, since the timeout covers every search). No pydantic-settings for three variables.
- **CORS**: GET only, from the listed origins.
- **Cache headers**: `Cache-Control: public, max-age=60` on successful search, document and sources responses (the data changes only when a load or snapshot import runs); `no-store` on errors and on health.
- **OpenAPI** at `/api/openapi.json`, docs at `/api/docs`, so a reverse proxy can route `/api/*` alone.
- **Rate limiting per IP waits for Phase 2** (ROADMAP): behind Caddy, the client's address comes from `X-Forwarded-For`, which only exists once there is a proxy; a limiter written now would count the proxy as one client or trust a header anyone can send. *Built in 2b-3 (DESIGN 11.3).*
- **New dependencies**: `fastapi`, `uvicorn`. *(build)* Dev only: `httpx2`, because Starlette's `TestClient` warns that `httpx` is deprecated and switches to `httpx2` when it is installed (not in the list Yuhan OK'd; flagged to her 2026-12-07).
- **Files**: `api/app.py` (`create_app`, CORS, error handlers, cache headers), `api/settings.py`, `api/schemas.py` (response models), `api/catalog.py` (SQL for documents and sources), `api/routes.py`; `serve` in `cli.py`.

### 8.4 Tests

- Integration (`fanchive_test`, through `TestClient`): search with repeated and aliased parameters gives what `search()` gives; an unknown parameter, an empty term and a bad regex are 422 in one shape; a timeout is 503; a document returns exactly the whitelisted fields, 404 for an unknown id, 422 for a malformed one; the privacy branches on `fan`, `media` and featured rows; source counts and a year boundary at Shanghai midnight; health 200, and 503 *(build: unit test)* with an engine whose connections fail with psycopg's `OperationalError` (a real closed port takes the full 10 s connect timeout on Windows, which retries a refused connection); the CORS header for a listed origin and none for another; the cache headers.
- Unit: settings parsing (CORS list, `*` refused, timeout); the OpenAPI guard.

## 9. Frontend (PWA)

- React + Vite + TypeScript. Reuse the i18n approach from rv-simulator (zh/en JSON files).
- Pages (structure decided 2026-12-08, §9.1 "Second round"): **Home** (the idol's cover on top, then the search box and the year strip; results, filter sheet and **Document** pages under it), **Representative works** (later), **Fact-check** (Phase 3, §10). Header: **display settings** and **About** (guide, sources with coverage per year, privacy and takedown, contact).
- Shareable URLs: all search state lives in the query string.
- Installable, offline shell; search needs network.

### 9.1 Layout sketch v1 (2026-12-08, open for discussion)

Six phone screens (390 px wide), drawn with real data from the dev database: search home, results, filter sheet, document, sources, states and errors. Private canvas: https://claude.ai/artifact/F1T53LuNwMdtCd7DNRSL89 (Yuhan's account). The canvas viewer does not open on Yuhan's iPhone ("This browser isn't supported"), so the same screens are also a plain page: https://claude.ai/artifact/HmET4cjH7FVmDYwMMP9qzx. Layout: bottom tab bar (Search, Sources, About); UI in zh by default with an EN toggle; her text is never translated; system fonts only. Proposals waiting for Yuhan:

1. The search box splits on spaces into `all` terms; `any`, `not` and `regex` live in the filter sheet.
2. A per-year strip on the home page shows the 2010-2018 gap; one bar is ~15 px, too small to tap, so the strip opens Sources and the year filter stays in the sheet.
3. Photo posts have empty text, so a result card can only say "no text": add `media_count` to search results? (API change)
4. Prev/next pager with the page in the URL, not "load more"; snippet newlines shown as spaces.
5. A filter appears only when `/api/sources` gives it two or more values (derived): in the demo platform equals source and every row is `idol` and `zh`, so platform, role and language are hidden. An Apply button, no live count.
6. The two 503s (database down, search too slow) differ only in their `detail` text: add an error type to the 503 body? (API change)
7. Postgres's regex message is English: show a zh line, plus the raw message small.
8. No query highlights in the document's full text in v1 (would need `normalize()` in the browser or positions from the API).
9. Sina image URLs are `http://` and may refuse hotlinking (**unverified**): try inline, fall back to the original page.
10. `fetched_at` is not shown on the document page: the API never sends it. The About page is plain text and not drawn.

**Yuhan's answers (2026-12-08).** Users are fans who want to follow the idol's life in time order, early years above all; judge every screen by that (§1).

- Decided: 1, 4, 5, 7, 10 as proposed; 6 yes (error type on the 503 body, API change); 8 no highlights in v1.
- 2 changed: years are tappable. Tapping a year lists all of that year's posts from her own accounts, every platform, in date order. The API already does this (a query with no terms, `from` = `to` = that year; §7.1). Open: how to make a year a big enough target (see the proposals below).
- 3 and 9 changed: show photos on our page (document page, and on result cards for photo posts), keep the "see the original" button; "N photos" text only as the fallback when images do not load. Open: how images load (probe in the second round below), and what search results carry for media (API change).
- 11 (Yuhan's additions, open): (a) light/dark theme, following the system, with a manual switch; (b) an idol theme in the pack YAML: colour (厉娜: tangerine #FF8D25, given by Yuhan) and icon (snowflake), plus a cover with profile facts (birthday, birthplace, constellation); (c) text size, following the system, with a manual larger size; (d) zh/en UI, original content never translated (already item 10).

**Second round (2026-12-08).** Yuhan agreed to every proposal Claude made on the open points above. Decided:

- **Year strip** (item 2): scrolls sideways; one button per year, 44 px wide, with the bar and the post count; an empty run of years (2011-2017 today) is one narrow labelled break; it opens at the earliest year. A tap opens results with `from` = `to` = that year and `sort=oldest` (§7.1 already has both: no API change). The per-year bars on the Sources section are tappable the same way.
- **Light/dark** (11a): follows `prefers-color-scheme`; a three-way switch (system / light / dark) stored on the device and applied by a small script in `<head>` before the first paint, so the page never flashes white.
- **Idol theme** (11b): #FF8D25 on white is 2.3:1 (calculated), below the 4.5:1 text minimum, so the idol colour fills bands, bars and buttons with dark text (7.4:1, calculated); text and links use a darker shade, e.g. #B85600 (4.8:1, calculated). Dark mode needs its own check. Source colours move away from orange (the sketch's Weibo #C2671A clashes). The snowflake is an SVG icon, not the emoji (emoji differ per phone and cannot take the theme colour).
- **Text size** (11c): sizes in `rem`; `font: -apple-system-body` so iOS Dynamic Type applies (**unverified** on her iPhone); a manual standard / large switch. Theme, text size and language sit in one **display settings** sheet in the header.
- **Cover**: on top of the home page, not a separate page (one tap fewer before every search): idol colour band, light snowflake pattern, name, a few profile facts, then the search box.
- **Page structure** (Yuhan's): cover on top, then search posts; **Representative works** at the same level (resources about her work, not only her own posts, e.g. 超级女声 2006, 后会友期 / I Miss You; several columns; not part of search; a rough idea for later, the place is reserved); **Fact-check agent** (BYOK, Phase 3). Toolbar: display settings, help/guide, contact and ethics claims. Claude's choice where Yuhan left it open: help, sources, privacy and takedown, and contact are sections of one **About** page (one header button); Sources stops being a tab. A section that does not exist yet gets no tab (a tab to an empty page is a dead end), so v1, with only Home, has no tab bar.
- **Profile facts**, given by Yuhan (2026-12-08) from two sources; the page shows only these, each with its source, and Claude adds no fact from memory. **FC** = her official fan club's post, https://weibo.com/8247893918/5373651860063814 (the primary source; where it and Baike differ, FC wins). **BK** = Baidu Baike, https://baike.baidu.com/item/%E5%8E%89%E5%A8%9C/2003055 (crowd-edited; used only for facts FC does not give, with the entry's reference link where it has one).

  | Fact | Value | Source | Shown on |
  | --- | --- | --- | --- |
  | 姓名 | 厉娜 | FC (BK 本名 agrees) | cover |
  | 英文名 | LiNa | FC (BK 外文名 writes Li Na) | cover |
  | 小名 | 小雪 | FC (BK lists it as 别名) | cover |
  | 生日 | 1983-02-23 | FC (BK agrees) | cover |
  | 星座 | 双鱼座 | FC (BK agrees) | cover |
  | 爱好 | 唱歌 | FC | cover |
  | 粉丝名 | 雪梨 | FC (BK agrees) | cover |
  | 保护色 | #FF8D25 | FC | the idol theme colour (11b) |
  | 微博 | @厉娜 | FC | About |
  | 居住地 | 北京 | FC | About |
  | 出生地 | 浙江省金华市磐安县 | BK entry | About |
  | 血型 | A型 | BK, https://baike.baidu.com/reference/2003055/533aYdO6cr3_z3kATPOKzPr1Yy_EP9WvuLWAUORzzqIPmGapB57gVZg-5Zky6v5qEUXIv5UtMYNAz7HzAlQ | About |
  | 身高 | 166 cm | BK, https://baike.baidu.com/reference/2003055/533aYdO6cr3_z3kATKeCmPr1Yy7MYtz_trbUVuFzzqIPmGapB4OrC9FitZk88fooGUTYpJlwL98bkOflC0pG5ug | About |
  | 性别, 民族, 国籍 | 女, 汉族, 中国 | BK entry | About |

  (Corrected 2026-12-09: the table first said "雪梨 (pear emoji)"; Yuhan confirmed the same day: the fan name is 雪梨 alone; 🍐 is the fans' emoji for it, not part of the name.) BK also cites two references for 星座 (https://baike.baidu.com/reference/2003055/533aYdO6cr3_z3kATKGCmv33Zn3HNIuku7zSW7dzzqIPmGapB4vrTsYx48MpsPRoGUTYoJ1hadcZ2cv4CkJE6-g and the 身高 one); FC is the source shown. Claude's choice: the cover shows only FC facts (the fans' own source), name and English name as the heading and five short facts under it; Baike-only facts go to About. They go into the pack as `theme:` and `profile:` (each fact with its source), which is a pack schema change (`Pack` forbids unknown keys) plus a way for the API to serve them: part of the PWA plan.
- **Images**: probe 2026-12-08 (`scripts/spike/media_probe.py`, details in SOURCES.md "Image probe"). The Sina blog images do not show: every one of the 3 returns Sina's grey "image unavailable" placeholder, with a foreign Referer, with none, and over https. Baidu `pics*.baidu.com` images (520 of the mirror's 589 media) refuse a foreign Referer (403), which is what a plain `<img>` on our site sends; with no Referer over https one image loaded, the other requests timed out. `b.bdstatic.com` (26) serves with a foreign Referer. So the blog shows the "N photos" fallback, and most mirror photos load only with `referrerpolicy="no-referrer"`. **Decided (Yuhan, 2026-12-08, Claude's recommendation): no `no-referrer`.** The 403 is Baidu's hotlink protection, a deliberate rule, and getting past it would need an ETHICS.md exception; it also worked once in four tries. So in v1 every photo post, blog and mirror, shows "N photos" plus a clear "see the photos in the original post" button, and no `<img>` points at a platform host. The 26 `b.bdstatic.com` images would load without getting past anything, but photos on 26 of 589 media would make the rest look broken: left for later, with the question of our own copies or the Phase 4 Weibo source.
- **`httpx2`** (Yuhan left it to Claude): kept as a dev dependency. Starlette's `TestClient` deprecates `httpx` for it; it is dev-only and never shipped.

**Sketch v2 (2026-12-08).** Six phone screens as a plain page on claude.ai (private to Yuhan; PNGs sent too): Home (light), results after tapping 2007, a document with the photo fallback, About, the display settings sheet, Home (dark). Real dev-database data. The filter sheet and error states are unchanged from v1. Applied from the second round: cover band in #FF8D25 with a snowflake pattern and five fan-club facts; header with two labelled buttons, 显示 and 关于, and no tab bar; year strip with 2011-2017 as one 无记录 block; photo posts as a "N 张照片" chip and a dashed fallback box with 去原文看照片; About with the five sections and a source tag (粉丝团 / 百科) on every fact. Changes and proposals, open for Yuhan:

- **P1 从头读起** (read from the start): a button under the year strip on Home that opens all posts oldest first (no terms, `sort=oldest`; no API change). It puts the early-years goal one tap from the cover.
- **P2 更早 / 更晚** (earlier / later) on the document page, across both accounts, so a fan can read the archive like a diary. API change: the document response gets the ids of the previous and next documents by publish time.
- **Source colours**: Weibo moves from orange to teal #1E7B72 (5.1:1 on white, calculated); the blog stays navy #2B4C7E.
- **Dark mode**: the idol colour is usable as text in dark (#FF8D25 on #121214: 8.1:1, calculated), so dark links use it directly; light links use #B85600. The source colours as bars on the dark ground: contrast **unverified**.
- **Results for a year**: the strip stays on top with the year marked; an oldest/newest switch defaults to oldest; a line says how many posts and from which sources.

**Decided (Yuhan, 2026-12-09):** P1, P2 and the teal Weibo colour yes, and every other sketch v2 proposal as drawn (dark links in #FF8D25, light links #B85600, the year results layout, the cover showing only fan-club facts). The build follows sketch v2; the plan is §9.2.

### 9.2 Build plan (decided 2026-12-09)

The PWA as sketch v2 draws it, plus the API and pack changes it needs. Four batches, each code + tests + docs + one commit; each needs a push OK as usual.

**7a. Backend changes (no database schema change).**

- **Pack `theme:` and `profile:`** in `packs.py` (`Pack` forbids unknown keys, so this is a pack schema change) and `packs/lina.yaml`. `theme`: `color` (#FF8D25, source `fc`), `icon` (`snowflake`, one of the SVG icons the web app ships). `profile`: `sources` (`fc`, `bk`: name, URL) and `facts` (key, label `{zh, en}`, value `{zh, en?}`, source id, optional reference URL, `shown_on`: `cover` or `about`), exactly the §9.1 table. A fact whose source id is not listed is refused at load. English values: only where the fact is the same in both languages (the date, LiNa, 166 cm); the rest show the zh value in the en UI until Yuhan gives one. Claude adds no fact.
- **How the PWA gets them: at build time, not from the API.** `fanchive export-web --pack ../packs/lina.yaml` writes `web/src/generated/pack.json` (display name, theme, profile; nothing else from the pack). The colour must be known before the first paint and in the web manifest, and the cover must work offline; an `/api/pack` call would give a flash of the default colour and a blank cover offline. The file is committed; CI regenerates it and fails on a difference (drift check, like the migration test). One deployment serves one pack, so a build per pack is no loss.
- **Media counts in search results**: `SearchResult` gets `image_count` and `video_count`, counted in SQL from `documents.media`. **Emoticons stop counting as photos**: the blog parser gives them a new media type `emoticon` (hosts `blog.sina.com.cn/images/face/` and `blogimg.sinajs.cn/images/control/face/`, SOURCES.md); `parser_version` bumps; a reload updates the affected blog rows through the normal `load` (rows that differ are rewritten; no migration). The document page counts the same way.
- **P2**: `DocumentOut` gets `prev_id` and `next_id`: the documents just before and after by `(published_at, id)` across all sources (the id breaks ties, so the chain never skips or loops). Two lookups on the existing `published_at` index.
- **503 error type**: the body becomes `{"detail": "...", "type": "database_unavailable"}` or `"search_timeout"`, so the PWA picks its message by `type`, never by text.
- **`fanchive openapi`** prints the OpenAPI JSON with no database; written to `web/openapi.json`, committed, drift-checked in CI like `pack.json`.
- Tests: integration for counts (an emoticon-only post counts 0 photos), prev/next at both ends and on equal timestamps, the 503 types; unit for the pack models and the export. Every new test mutation-verified.

**7a details (written 2026-12-09, before the code; built the same day).**

- **Pack format.** Both keys optional in `Pack` (a pack is crawl config first); `export-web` refuses a pack without them.

  ```yaml
  theme:
    color: "#FF8D25"        # #RRGGBB
    color_source: fc        # a profile source id
    icon: snowflake         # a name; the web app checks it ships the icon (7b test)
  profile:
    sources:
      - id: fc
        name: { zh: 官方粉丝团微博, en: Official fan club (Weibo) }
        tag:  { zh: 粉丝团, en: Fan club }      # the short label on each fact
        url: https://weibo.com/8247893918/5373651860063814
    facts:
      - key: birthday
        label: { zh: 生日, en: Birthday }
        value: { zh: 1983年2月23日, en: "1983-02-23" }
        source: fc
        shown_on: cover     # title | cover | about
  ```

  `shown_on: title` *(build)* marks the two facts that make the cover's heading (姓名, 英文名), so the web app never picks facts by key. zh values in FC's own wording (生日 1983年2月23日). Refused at load: a source or fact id used twice, a fact or `color_source` naming no listed source, a URL that is not `https://`. The icon is checked as a name only (`^[a-z0-9-]+$`): the list of icons lives once, in the web app.
- **Emoticons** (measured 2026-12-09 on the saved blog run): 39 of the blog's 188 media are smileys under four prefixes, `blog.sina.com.cn/images/face/` 23, `blogimg.sinajs.cn/images/control/face/` 10, `simg.sinajs.cn/blog/images/face/` 4, `my.blog.sina.com.cn/images/face/` 2; the other 149 are photos. Rule: a host under `sina.com.cn` or `sinajs.cn` and a path with `images/face/` or `images/control/face/`. `parser_version` `sina_blog:2`.
- **Counts** in the search SQL: `jsonb_array_length(jsonb_path_query_array(media, '$[*] ? (@.type == "image")'))`, the same for `video`. No `audio_count`: no source has audio.
- **Prev / next**: `WHERE (published_at, id) > (:published_at, :id) ORDER BY published_at, id LIMIT 1`, and the mirror image for prev (a row-value comparison: the id breaks ties). Postgres orders `uuid` by its bytes, as Python does. Open for Phase 4: once fan sources exist, whether 更早 / 更晚 should step only through `idol` rows (today every row is `idol`).
- **503 model**: `ServiceUnavailable {detail, type}` with `type` a `Literal`, declared on the router as every endpoint's 503 response, so `openapi.json` (and the web types made from it) carries the shape.
- **Generated files**: `fanchive openapi --out ../web/openapi.json` (an app built with an engine that never connects: SQLAlchemy connects only on first use) and `fanchive export-web --pack ../packs/lina.yaml --out ../web/src/generated/pack.json`. UTF-8, LF, two-space indent, trailing newline. **The drift check is a pytest test** in the existing backend job: it builds both in memory and compares them with the committed files, so 7a changes no CI config; the 7b `web` job only reads them.

**7b. `web/` skeleton and the static screens.**

- **Stack**: React, Vite, TypeScript (strict), vitest + Testing Library + jsdom, ESLint with typescript-eslint, `react-router` (three routes), `vite-plugin-pwa` (7d), `openapi-typescript` (dev: TypeScript types from `web/openapi.json`, so a renamed API field is a compile error in the web app). **No Tailwind**, a choice for Yuhan to overrule: the theme is a dozen CSS variables switched by the pack colour, dark mode and text size, which plain CSS (CSS modules) does directly; Tailwind would add a build plugin and its own class vocabulary for that.
- **Routes**: `/` Home (cover, search box, year strip, 从头读起), `/search?...` results, `/d/:id` document, `/about`. The search URL uses the API's own parameter names (`all`, `any`, `not`, `regex`, `from`, `to`, `source`, `sort`, `page`), so a shared link is the query and one module maps URL to request. The router's base comes from Vite's `import.meta.env.BASE_URL`, never from the hostname.
- **i18n** as in rv-simulator (one module per language, no library), typed: `zh.ts` is the source, `en.ts` must have the same shape, so a missing English string is a compile error. zh by default.
- **Display settings** (theme system/light/dark, text standard/large, language) in `localStorage`, applied by a short inline script in `index.html` before the first paint (no white flash). Sizes in `rem`, `font: -apple-system-body` for Dynamic Type (**unverified** on her iPhone until 7d).
- **Screens this batch**: header (显示, 关于), cover, year strip from `/api/sources` (empty years merged into one break, derived from the data), About (facts with source tags, sources with per-year bars, privacy and takedown, contact).
- **Dev**: the Vite dev server proxies `/api` to `fanchive serve` on 127.0.0.1:8000, so no CORS setup locally. The production API address is a build variable (`VITE_API_BASE`), set in Phase 2.
- **CI** (`.github/workflows/ci.yml`, a red line: Yuhan's OK needed): a `web` job, `npm ci`, typecheck, lint, vitest, `vite build`, and the two drift checks.

**7b details (written 2026-12-09, before the code; built the same day).**

- **Layout.** `web/package.json` (scripts `dev`, `gen`, `typecheck`, `lint`, `test`, `build`), `vite.config.ts` (vitest config in the same file), `tsconfig.json`, `eslint.config.js`, `index.html` (with the boot script), `src/`: `main.tsx`, `App.tsx` (routes), `api/`, `i18n/`, `display/`, `theme/`, `icons/`, `home/`, `about/`, `layout/`, `styles/`. CSS modules next to their component.
- **API types** *(changed from 7a's "drift-checked in CI like `pack.json`")*: `npm run gen` runs `openapi-typescript openapi.json -o src/generated/api.ts`. `api.ts` is **not committed** (git-ignored) and is rebuilt before `dev`, `typecheck`, `test` and `build` (npm `pre*` scripts), so it cannot drift; `openapi.json` stays the one committed copy, checked by the backend test. The CI `web` job therefore has no drift step of its own.
- **Colours are derived, not hand-picked.** `theme/contrast.ts` computes the WCAG 2 contrast ratio; `theme/palette.ts` derives every shade from the pack colour, so a second pack with another colour gets legible text without a designer. Rules and their values for #FF8D25 (all **calculated**, scratch script and the unit tests):
  - fill: the pack colour itself, both schemes;
  - text on the fill: near-black #1A1A1A or white, whichever contrasts more (#1A1A1A, 7.5:1);
  - idol text and links, light scheme: the pack colour mixed toward black in 1 % steps until 4.5:1 on #FFFFFF: **#B0611A (4.6:1)**, instead of the sketch's hand-picked #B85600 (4.8:1); both pass, the derived one is what a second pack would get;
  - idol text, dark scheme: mixed toward white until 4.5:1 on #121214; #FF8D25 already has 8.1:1, so unchanged (as decided);
  - source colours per platform (`weibo` teal #1E7B72, `sina_blog` navy #2B4C7E) get the same rule per scheme. **Found while writing this: on the dark ground they fail**, teal 3.7:1 and navy 2.2:1 (calculated), so the sketch v2 "unverified" item is settled: dark mode uses derived lighter variants, #378A82 (4.6:1) and #667EA2 (4.5:1). A platform the table does not know gets a neutral grey, so a missing entry shows as grey, not as a wrong colour.
  The shades are set as CSS variables by `main.tsx` before the first render; nothing idol-coloured exists on the page before that.
- **Display settings.** Stored in `localStorage["fanchive:display"]` as `{theme: system|light|dark, text: standard|large, lang: zh|en}`; a missing or broken value falls back field by field to `system`, `standard`, `zh`. The boot script in `index.html` resolves them before the first paint and sets `<html data-scheme="light|dark" data-text="standard|large" lang="zh-CN|en">`; with `system` it asks `matchMedia("(prefers-color-scheme: dark)")`, and the app follows later system changes. CSS has one variable block per scheme keyed by `data-scheme` (not `light-dark()`, which needs Safari 17.5). The boot script cannot import the TypeScript module, so the two are kept in agreement by a **differential test**: it runs the script text from `index.html` in jsdom for a table of stored values and compares the attributes with what `display/settings.ts` resolves. Text size: `font: -apple-system-body` on `<html>` where supported (Dynamic Type), sizes as `calc(var(--text-scale) * N rem)` with the scale 1 or 1.2.
- **i18n.** `i18n/zh.json` is the source and `en.json` its translation, flat dotted keys, `{n}`-style placeholders for counts: JSON, as in rv-simulator, because zh strings in a `.ts` file would break the ASCII-only source rule. `en.json` is assigned to the type of `zh.json`, so a missing English key is a compile error; a test also refuses extra keys and empty strings. `useT()` from a React context; `lang` comes from the display settings. Pack values: `value[lang] ?? value.zh` (§9.2 7a).
- **Icons.** `icons/index.tsx` is the one list of shipped icons (name to inline SVG component). The snowflake is drawn for this project (six arms, `currentColor`). A test checks that `pack.json`'s `theme.icon` is in the list (7a: "the web app checks it ships the icon").
- **Cover.** The heading is the `shown_on: title` facts in pack order, the list under it the `cover` facts, never chosen by `key`; a line under it names their sources with links. Snowflake pattern: a few icon copies at low opacity, `aria-hidden`.
- **Year strip.** From `/api/sources`: documents per year summed over sources, from the first year with data to the last; a run of years with none (one or more) becomes one break labelled with its range. Each year is a link to `/search?from=Y&to=Y&sort=oldest` (44 px wide, bar height by count). 从头读起 links to `/search?sort=oldest`. While loading: a placeholder line; if the call fails: one line saying the archive cannot be reached (the full error states are 7c).
- **About.** Sections: guide (how search and the year strip work), profile (every fact, title + cover + about, each with its source tag, and the reference link where the pack has one), sources (each source with its count, first and last date and per-year bars, tappable like the strip), privacy and takedown (ETHICS.md: what is collected, full text only for her own posts, how to ask for removal), contact. **Contact is the repo's GitHub issues page and Yuhan's email** (email added on her decision, 2026-12-09, below). Wording: Claude drafted zh and en; Yuhan reviewed the zh of About and the 7c screens and approved it as is (2026-12-10).
- **Routes in 7b**: `/`, `/about`, and placeholders for `/search` and `/d/:id` (filled in 7c; nothing is released before 7d), plus a not-found page.
- **Tests** (vitest, jsdom; every one mutation-verified): contrast values against known pairs; every derived shade meets its ratio in both schemes; settings parsing; the boot-script differential test; the icon check; zh/en have the same keys, no empty string and the same placeholders; year-strip gaps (one empty year, a run, no data, sum over sources); Cover picks by `shown_on` (a test pack with renamed keys) and falls back to zh; About shows each fact once with its tag; year links carry the right query.
- **Dependencies beyond the approved list**, required by it: `@types/react` and `@types/react-dom` (React ships no types), `@testing-library/dom` (a peer dependency of `@testing-library/react`). Not added: `eslint-plugin-react-hooks` (would catch hook-order bugs; not on the list, proposed instead).
- *(build)* **TypeScript 5.9, not 7**: openapi-typescript 7.13 accepts only 5.x and typescript-eslint stops below 6.1; npm refused the install rather than mixing them, and nothing was forced. The year-strip logic is `home/strip.ts`: `yearStrip.ts` next to `YearStrip.tsx` is one file on Windows' case-insensitive disk. About lists sources oldest first. Checked in headless Edge through a 390 px iframe (headless windows are wider than a phone), light and dark, on the dev database.
- **CI `web` job**: Node 24, `npm ci`, `npm run typecheck`, `npm run lint`, `npm test`, `npm run build`, actions pinned to SHAs like the backend job.

**Yuhan's answers on 7b (2026-12-09).** Colours: a free hand within her colour family (orange, brown, wood; snowflake or pear as colour or pattern), clear in both modes, no need to ask. About texts: she reviews the zh wording before the first release (the merge to `main`), not before. Contact: "no worries, keep the contact info", read as: GitHub issues stays, no dedicated address (Claude's reading; her email stays out of the repo). **Corrected by Yuhan, 2026-12-09:** the About page gives her email as well, next to the GitHub issues link (her decision; the repo and the app are public, so the address is world-readable and can be harvested by spam bots; Claude flagged this to her). It is a `mailto:` link and a constant in `about/About.tsx`, the only place in the repo it appears. The three extra packages: approved. Push of 7b: approved and done.

**7b colour pass (written 2026-12-09, before the code).** Replaces the neutral greys and the flat orange band of 7b.

- **Look.** Light: warm paper ground, cream cards, warm near-black ink, a brown-orange link colour; the cover is a gradient from the pack colour to a deeper burnt orange with white snowflakes. Dark: a walnut-brown ground instead of cool grey, a rust-to-walnut cover with light ink (the bright orange band was the loudest thing on a dark screen), the pack colour itself for links and bars. Pear is not used as a colour: a fourth hue next to orange, teal and navy would compete with the source colours, which carry meaning.
- **Derived from the pack colour, every variable.** `palette.ts` builds each scheme from fixed neutral bases (white and #141414 ink for light, #121212 and #F0F0F0 for dark) tinted a few per cent toward the pack colour: ground, card surface, lines, ink. Then the text colours are fitted as before. A second pack with a blue colour gets cool paper, not orange paper.
- **Every text colour passes on every ground of its scheme** (ground and card surface), not only on the page ground: fitted against the ground it contrasts least with. Found while calculating: a link shade fitted to the ground alone is 4.3:1 on the cream card. The source colours, muted text and links all follow this rule.
- **Bars and other non-text marks: 3:1** (WCAG 1.4.11): the year-strip and About bars get their own shade, fitted to 3:1. The flat #FF8D25 bars in 7b were 2.3:1 on white (calculated), below it.
- **Cover text: 5:1 at both ends of the gradient**, so the gradient never takes the text below AA anywhere. Light: dark ink on the pack colour, the far end is the deepest mix toward black that still gives 5:1. Dark: light ink, the near end is the pack colour mixed toward the ground until light ink reaches 5:1, the far end a further step toward the ground.
- **Set at build time, not at runtime.** A Vite plugin (`theme/vitePlugin.ts`, `transformIndexHtml`) computes the variables from `pack.json` and writes one `<style>` block into `index.html`, one rule per `data-scheme`. In 7b `main.tsx` set the idol variables after the bundle loaded, and `global.css` held the scheme greys by hand with a test keeping them equal to `palette.ts`; now there is one source, the page has its colours before any script runs, and dev and build use the same code. `global.css` keeps only type and layout.
- **Source colours by CSS variable**: the style block defines `--src-<platform>` for each known platform and `--src-unknown`; an element in a source colour uses `var(--src-<platform>, var(--src-unknown))`, so an unknown platform falls back to grey in CSS itself. A platform name that is not `[a-z0-9_]+` goes straight to the unknown colour.
- **Tests**: every text variable passes 4.5:1 on every ground of its scheme and every mark variable 3:1, for the pack colour and for a few other pack colours (blue, green, a pale yellow, a near-black); cover text passes at both gradient ends; the plugin writes the block into `<head>` and both scheme rules; every `var(--x)` read by any CSS file in `src/` is defined by `global.css` or the style block (derived by scanning the files, so a renamed variable cannot leave a component unstyled without failing a test).
- *(build)* Values for #FF8D25 (**calculated** by `palette.ts`, read from the built `index.html`). Light: ground #FFFAF6, card #FFF4E9, line #FFE6CF, ink #221B15, muted #746F6B, links #A85D18, bars #D4751F, cover #FF8D25 to #D1741E with ink, white flakes; sources teal #1E7B72 and navy #2B4C7E unchanged. Dark: ground #231B13, card #312214, line #412B16, ink #F1EAE4, muted #918A84, links and bars #FF8D25, cover #91541C to #6B4019 with light ink, orange flakes; sources #509891 and #798EAE (lighter than 7b's because the walnut ground is lighter than #121214). Two more rules came out of testing other pack colours: **the fill moves too** (for a mid-tone green, #2E8B57, neither ink nor white reaches 4.5:1 on it, 4.2:1 at best, so the fill steps away from its text colour; #FF8D25 is unchanged), and **the flake colour is derived** (white flakes vanish on a pale-yellow cover, 1.1:1; the flake falls back to the cover's text colour when the preferred one is below 1.5:1 against either cover end). The theme modules are loaded by `vite.config.ts`, so their imports carry `.ts` extensions and the pack JSON an import attribute (`with { type: "json" }`, `allowImportingTsExtensions` in tsconfig): Vite 8 warned that its planned native config loader needs them. Checked in headless Edge at 390 px on the dev database, light and dark.

**7c. Search, document, errors.** Results list (cards with the source colour, date, title, snippet with highlights, the "N 张照片" chip), the year view (strip on top, oldest/newest switch defaulting to oldest, count line), the filter sheet (filters shown only with two or more values, Apply), pager with the page in the URL, the document page (full text, photo fallback box with 去原文看照片, 更早 / 更晚), and the v1 error states (422 next to its field, the zh line for a bad regex with Postgres's message small, 503 by `type`, offline). Unit tests on the pure parts: URL to query and back, year-strip gaps, error mapping.

**7c details (written 2026-12-09, before the code).** Follows sketch v1 screens 2, 3, 4 and 6 (results, filter sheet, document, states), with the v2 changes already decided (cards with the source colour, the "N 张照片" chip, the year view, 更早 / 更晚, no images).

- **Home search box** (v1 screen 1, missing from 7b): under the cover, a search field and a 搜索 button. The text splits on white space, ASCII and the ideographic space U+3000 (zh keyboards type it), into `all` terms (§9.1 item 1); an empty box opens all posts, oldest first, the same as 从头读起. No "try these" chips: picking example words is curation nobody asked for.
- **URL and query, one module** (`search/url.ts`). `parseSearch(URLSearchParams) -> {query, problems}` and `searchParams(query) -> URLSearchParams`, inverse of each other for every query the app writes (a round-trip test over a table). Known keys are the API's (`all`, `any`, `not`, `regex`, `from`, `to`, `platform`, `source`, `role`, `lang`, `sort`, `page`). **A key the app does not know, or a value it cannot read** (`page=abc`, `sort=x`, a second `regex`), is a problem: the page names it and calls nothing, instead of dropping it (dropping widens the query, the reason the API refuses unknown parameters, §8.1). Range checks (years 1900-2100, term length) are left to the API: its 422 is the one place they are written. The written URL leaves out the defaults (`page=1`, `sort=newest`) so a link stays short; `page_size` is never written (20, the API's default).
- **Sort default**: `newest`, the API's, for keyword searches (as v1 drew it); every link the app makes for reading in time order (a year, 从头读起, the empty search box) carries `sort=oldest`.
- **Results page** (`/search`): a search bar on top (the `all` terms joined by a space, a clear button, a 筛选 button with a dot when any sheet field is set); when the query is a single year (`from` = `to`), the year strip with that year marked (`aria-current`) and scrolled into view; a count line (`N 条结果`; for a plain year view, also each source's count that year, from `/api/sources`, so no extra request); the newest/oldest switch; the cards; the pager.
- **Card**: a dot in the source colour (`var(--src-<platform>)`), the source name (`/api/sources` `name[lang]`, falling back to zh, then to `source_key`), the date; the title as segments, the snippet as segments with `<mark>` for hits and `…` drawn where `cut_before` / `cut_after` say (§7.3: the API never adds one); a "N 张照片" chip when `image_count` > 0 and "N 段视频" when `video_count` > 0. A card with no title, no snippet and no media says 无文字. The whole card is one link to `/d/:id`.
- **Dates** (`search/dates.ts`): `published_at` is UTC; shown in Asia/Shanghai through `Intl.DateTimeFormat` parts (not `toLocaleString`, whose shape differs per browser), by `date_precision`: `exact` `2008-10-07 20:38`, `day` `2008-10-07`, `month` `2008-10`, `year` `2008`, `unknown` 日期不详. The document page adds 北京时间.
- **Pager**: ‹ 上一页 / 第 p / N 页 / 下一页 ›, each a link with the page in the URL; none on a single page. A page past the end (`results` empty, `total` > 0) says so with a link to the last page.
- **Filter sheet** (v1 screen 3), a dialog like the display sheet: years from / to (selects over the years `/api/sources` reports, plus 不限), sources (checkboxes with counts, oldest source first as on About; *(build)* the API lists the mirror first, seen in the first screenshot), sort, then 包含任一词 (`any`), 排除词 (`not`), 正则表达式 (`regex`, monospace, with the §7.2 note: case-insensitive, a newline counts as a space). **A list filter appears only with two or more values** in `/api/sources` (derived, §9.1 item 5): and a filter whose values split the sources exactly as the source filter does (one source per value) is hidden too, since it repeats that filter. In the demo: source shows; platform (one source each) is hidden; role (all `idol`) is hidden; `lang` is not in `/api/sources`, so it never shows (a URL may still carry it). The fields are a draft until 应用, which writes the URL with `page` reset; 清除 empties the draft; Escape and the backdrop close without applying.
- **Document page** (`/d/:id`, v1 screen 4 with v2's fallback box): a back link (to the results it came from, carried in router state; otherwise to Home), source tag in the source colour, author and role (本人 for `idol`), title, date with 北京时间, the text as paragraphs split at blank lines (single newlines kept as line breaks), then for media: a dashed box "N 张照片" / "N 段视频" with 去原文看照片 (emoticons are not counted, 7a); the main button 去{source} 看原文 to `url`, and 存档副本 when `archive_url` is set (nothing drawn when it is not); then 更早 / 更晚 to `prev_id` / `next_id`, with 已是最早一篇 / 已是最新一篇 at the ends. `text_withheld` (none in the demo) shows v1's state F instead of the text. **Links from the data are only drawn when they are `http:` or `https:`** (`safeHref`); anything else is shown as no link: the API's strings are data (DATAFLOW §5), and a `javascript:` URL in an `href` would run.
- **Errors, one mapping** (`api/errors.ts`, `describeError(error, online)`, pure): the client keeps the status and the parsed JSON body on `ApiError`; a fetch that rejects is a network failure.

  | Seen | Kind | Shown |
  | --- | --- | --- |
  | 422 with `detail[]` | `bad_query`, one entry per `loc[1]` field | next to its field: `all` under the search bar; `any`, `not`, `regex`, `from`, `to` in the sheet and as a line on the page with 修改 (opens the sheet); `type` `bad_regex`: 正则表达式有误 plus Postgres's message small (v1 state A); other types: 这个条件无法搜索 plus the API's message small |
  | 503 `database_unavailable` | `database` | 暂时无法搜索 + 重试 (state C) |
  | 503 `search_timeout` | `timeout` | 这次搜索太慢，被停下了 (state D), no retry button: the same query would be stopped again |
  | 404, or 422 on `/d/:id` | `not_found` | 找不到这一篇 |
  | fetch rejected, `navigator.onLine` false | `offline` | 现在离线 (state G) |
  | fetch rejected, online | `unreachable` | 连不上服务器 + 重试 |
  | anything else | `unknown` | 出错了 (HTTP n) + 重试 |

  A 503 without a known `type` is `unknown`, never guessed from `detail` text (7a). The home year strip keeps its one line. Error text uses a new `--danger` variable: a red (#C62828) fitted to 4.5:1 on ground and card in each scheme like every other text colour (colour pass rules); hits use `--idol` with `--on-idol`, the fill pair that already passes.
- **Loading**: three skeleton cards (`aria-busy`), state E.
- **Code**: `search/url.ts`, `search/dates.ts`, `search/filters.ts` (which filters show), `search/Results.tsx`, `ResultCard.tsx`, `FilterSheet.tsx`, `SearchBar.tsx`, `Pager.tsx`, `document/DocumentPage.tsx`, `api/errors.ts`, `api/useLoad.ts` (one loading hook with abort and retry, replacing `useSources`'s own), `ErrorCard.tsx`. Strings in `zh.json` / `en.json`.
- **Tests** (every one mutation-verified): URL round trip and problems (unknown key, bad page, two regexes, full-width space split, empty box); dates across Shanghai midnight and each precision; filter visibility from sources; error mapping table; `safeHref`; card (marks, `…` only where flagged, chips, 无文字, colour variable); results page with a stubbed `fetch` (loading, list, count line, pager links, page past the end, each error kind, a 422 `regex` shown with its raw message, the year marked); sheet (hidden filters, draft not applied until 应用, 应用 resets the page); document (paragraphs, fallback box, archive link only when set, prev/next and ends, withheld, not found, a `javascript:` URL drawn as no link).

**7d. PWA and the phone check.** Manifest (name, `theme_color` from `pack.json`, snowflake icons), service worker that precaches the app shell only; `/api/*` always goes to the network, so search offline shows the offline state, while cover and About still work. Then Yuhan opens it on her iPhone over the local network (`vite --host`, reachable only on her Wi-Fi): Dynamic Type, dark-mode source-colour bars, install to home screen. Then the `v0.1.0` tag (the merge to `main` needs her OK).

**7d details** (written before the code, 2026-12-09):

- **Manifest** from `pack.json` by `pwa/manifest.ts` (no hand-written copy): `name` and `short_name` = "Fanchive", the project name (Yuhan, 2026-12-10; the first build had `name` = the zh display name + " Fanchive"; the idol's name stays in the header and the tab title), `lang` zh-CN, `id`/`start_url`/`scope` `/`, `display: standalone`. `theme_color` and `background_color` = the light scheme's `--bg` (derived from the pack colour by `palette.ts`), not the raw pack colour: an orange bar above a paper-coloured header is a seam. `index.html` gets two `<meta name="theme-color">` with `prefers-color-scheme` media, light and dark `--bg`. Known: they follow the system scheme, not a forced 显示 choice.
- **Icons**: one SVG from `pwa/icon.ts` (the cover's light gradient, the white snowflake of `icons/index.tsx`, the glyph inside the maskable safe circle, 40% of the width), rendered to PNG 192, 512 and 180 (`apple-touch-icon`) by `scripts/render_icons.py` (Playwright with the installed Edge, a developer-machine step like the fixture scripts, not in CI). Committed under `web/public/icons/` with `icons.json` (the SHA-256 of the SVG they were rendered from). A test fails when the SVG differs from `iconSvg(pack colour)` or the PNGs were rendered from another SVG: a pack colour change cannot leave stale icons.
- **Service worker** by `vite-plugin-pwa` (`generateSW`, Workbox): precaches the build output (HTML, JS, CSS, icons, manifest); navigations fall back to `index.html` except `/api/`; no runtime caching, so `/api/*` never touches the service worker's cache and offline search shows 现在离线. *(build)* The browser's own HTTP cache still applies to `/api/*`: the API sends `public, max-age=60` (§8), so for a minute after going offline a search already made, and About's source list, still show their answer. Kept: it is the same answer the network would give. Cover, display settings and About's static sections work offline; after that minute, About's source list shows its load error.
- **Updates on the next launch**, not mid-read: `registerType: "prompt"` with no prompt UI, so a new worker waits until every tab or the installed app is closed (verified in Edge 2026-12-10, §9.4). Not `autoUpdate` (it reloads the page under a reader); a prompt banner is UI for a rare event, later if needed. Cost: a release reaches a reader one launch late.
- **Precache list** *(build)*: the glob already covers what `public/` copies into the build, so `includeManifestIcons` is off and `webmanifest` is not in the glob (the plugin adds the manifest itself); otherwise icons and manifest are listed twice. 9 entries, 462 KiB.
- **Dev server** has no service worker (`devOptions` off); `vite preview` serves the build with the same `/api` proxy as `vite dev`.
- **Checks**: unit tests on the manifest (fields from the pack, icon files exist), the Workbox options (`/api/...` excluded from the fallback, no runtime caching), the icon drift; then a real-browser run: `vite preview` + `fanchive serve`, Playwright with Edge (localhost is a secure context), wait for the worker, go offline, reload: cover renders, a search shows the offline state.
- **The iPhone check** is Yuhan's step: `npm run build && npx vite preview --host` on her Wi-Fi. Over plain http on a LAN address the iPhone registers no service worker (it needs https or localhost), so the phone checks Dynamic Type, dark-mode bars, the home-screen icon and standalone launch, not offline. Offline on the phone waits for an https deployment (Phase 2). Steps for her: start Docker Desktop, then in one terminal `cd backend && uv run fanchive serve`, in another `cd web && npm run build && npx vite preview --host`; Windows may ask to allow Node on private networks; open the `Network:` address on the iPhone (same Wi-Fi), then 分享 → 添加到主屏幕. Stop both with Ctrl+C afterwards: `--host` exposes the archive to everyone on that Wi-Fi while it runs.
- **iPhone check, done (Yuhan, 2026-12-09)** over a localhost.run https tunnel instead of the Wi-Fi address (her OK for that one run; commands in `CLAUDE.md`): text size follows iOS Text Size (Dynamic Type), dark-mode source-colour bars, home-screen icon and label, standalone launch, and offline (home, 显示, 关于 open; a new search shows 现在离线) all as expected. Being https, the tunnel also allowed the offline check the Wi-Fi way could not.

**New dependencies** (all in `web/package.json`, nothing global): react, react-dom, react-router, vite, @vitejs/plugin-react, typescript, vitest, @testing-library/react, jsdom, eslint, typescript-eslint, openapi-typescript, vite-plugin-pwa. Node 24.15 and npm 11.12 are already on this machine. No new backend dependency.

**Not in v1**: highlights inside the document's full text (§9.1 item 8), Representative works, the fact-check page, images (§9.1 Images), per-IP rate limiting (Phase 2).

**Decided (Yuhan, 2026-12-09):** the plan as written, the pack `theme:`/`profile:` schema change, the `web/` dependency list, no Tailwind, the CI `web` job (her OK covers adding it in 7b), the blog reload after the emoticon media type, and pushing.

### 9.3 UI polish pass, 7e (decided 2026-12-09)

Yuhan, 2026-12-09, after the iPhone check: the controls work but the placement is "too loose, like a new frontend guy just finished the features"; she wants compact emoji controls (☀️/🌙 theme, A/A+ text size, 中/EN language), one colour family, uniform buttons and switches, with her rv-simulator (github.com/byhAnita/rv-simulator) as the reference. What that app does, read from its `App.jsx`: compact 28 px icon buttons in one row (each shows what a tap gives: 🌙 in day mode, A+ at standard size), a tinted background and a 1 px border from the same family on every control, pill chips with emoji + label, one gradient main button and outlined secondary ones, pill switches (42x24 track, 16 px knob) for on/off settings, emoji before each settings heading, a centred card panel (radius 18, soft shadow, blurred backdrop).

Proposed for Fanchive:

1. **Header**: name left; right, four square icon buttons in one row (36 px drawn, 44 px tap area): 🌙/☀️ theme, A+/A text size, EN/中 language, ℹ️ About. Each tap applies at once; each shows what a tap gives (as rv-simulator) and carries an `aria-label` naming the action. The display sheet goes (`DisplaySheet.tsx` and its CSS are deleted: needs her OK). Cost: "follow system" stays the default until the first theme tap, after which there is no way back to it; its "her text is never translated" note moves to About.
2. **One control family** (`web/src/ui/`): `IconButton`, `Chip` (pill, emoji + label, selected = tint + accent border), `Button` (primary = the cover gradient, at most one per screen: 搜索, 应用; secondary = outlined pill), `Segmented` (pill pair, selected = tint, not a full orange fill: sort, any/not). `Switch` only when a real on/off setting appears; today there is none, so none is drawn.
3. **Colour family**: two new derived colours in `theme/palette.ts`, `--tint` (pack colour faintly over the ground) and `--line-accent` (control borders), each fitted by contrast like the others and tested; solid pack-colour fills only on the primary button and the year bars. Dark (walnut) follows from the same derivation.
4. **Emoji vocabulary**, one per concept, the same everywhere: 🔍 search, 📅 按年份浏览, 📖 从头读起, 🎛️ 筛选, 📷 photos, 🎬 videos, 🔗 看原文, ℹ️ About. Cover facts with an emoji per field (❄️ 小名, 🎂 生日, ♓ 星座, 🎤 爱好, 🍐 粉丝名): these are idol-specific, so they go into the pack's `profile:` entries (a small pack schema change: needs her OK) rather than into the web code. Source code stays ASCII: emoji live in `zh.json`/`en.json`, the pack, or `\u` escapes.
5. **Tighter layout**: header 48 px; search field and button joined into one pill with 🔍 inside; cards share one radius, border and padding scale (4/8/12/16 px); the filter sheet keeps its bottom-sheet form (a long form) but takes the new controls.

Build on `feat/ui-polish` (worth abandoning if she dislikes it). Checks: the existing tests move with the controls (labels, `aria-pressed`), new tests for the header buttons and the derived colours, mutation-verified; screenshots at 390 px light and dark before her phone check (a new tunnel needs her OK again).

**Decided (Yuhan, 2026-12-09):** all of the above, including deleting the display sheet (and losing "follow system" after the first theme tap) and the per-fact emoji in the pack.

**7e details (written 2026-12-09, before the code).**

- **Header toggles.** `DisplayProvider` also tracks the system scheme (a `matchMedia` listener) and exposes the scheme in use, so the theme button knows what a tap gives while the theme is still `system`. Pure functions in `display/settings.ts`: `toggleTheme(scheme)` (dark gives `light`, light gives `dark`), `toggleText(text)`, `toggleLang(lang)`. Each button's `aria-label` names the action ("切换到深色"); no `aria-pressed`, since the label already changes (a button that changes both its label and a pressed state reads twice). The About button is a link with the same look. The language note of the old sheet is already in About ("帖子按原文显示，不翻译"), so nothing moves; the `display.*` strings go.
- **Glyphs, one file.** `web/src/ui/glyphs.json` holds the emoji vocabulary (and the 中 label), keyed by concept; it is language-free, so it is not in `zh.json`/`en.json`. `ui/Glyph.tsx` draws one with `aria-hidden`, so the accessible name of a control is its words only. A test checks that every glyph key is used somewhere in `src/` and every used key exists (derived, not a hand list).
- **Control family as one CSS module** *(changed from "components")*: `ui/controls.module.css` with `iconButton`, `chip`, `primary`, `secondary`, `segmented`, `field`. Fanchive's controls are `<button>`, `<a>`, router `<Link>`, radio and checkbox labels; one class list applied to each keeps their semantics, where a component per control would need a polymorphic `as` prop for each. `ui/sheet.module.css` takes the backdrop and sheet styles the filter sheet borrowed from `DisplaySheet.module.css`. Radii and spacing as variables in `global.css` (`--r-control` 10 px, `--r-card` 14 px, `--sp-1..4` 4/8/12/16 px).
  - icon button: 36 px drawn, a pseudo-element widens the tap area to 44 px; tint ground, accent border.
  - chip: pill, glyph + label; selectable chips (the filter sheet's source checkboxes) wrap a visually hidden checkbox, selected = `:has(input:checked)` with tint and the 3:1 `--idol-mark` border.
  - primary: the cover gradient with `--on-cover` text (already 5:1 at both ends); one per screen: 搜索 (Home, results), 应用 (filter sheet), 看原文 (document).
  - secondary: outlined pill on the card surface.
  - segmented: a pill pair; selected = tint, `--idol-mark` border, bold; replaces the full orange fill of the sort switch.
- **Colours.** `palette.ts` adds `--tint` (the ground mixed toward the pack colour: 16 % light, 22 % dark) and `--line-accent` (the pack colour faded toward the ground as far as it keeps 1.8:1 on bg and surface: visible, softer than a 3:1 mark). The tint becomes a third ground for every text colour, so ink, muted, idol text, source colours and danger pass 4.5:1 on it too (tested for every test pack colour). Hit marks in results keep the solid fill (the reader's eye finds them).
- **Pack emoji.** `Fact.emoji`: optional, 1-8 characters, none ASCII (`^[^\x00-\x7F]{1,8}$`). `packs/lina.yaml` gives the five cover facts theirs; `pack.json` is regenerated (the drift test covers it). Cover and About show `emoji label`; a fact without one shows the label alone.
- **Cover.** Facts become outlined pills on the gradient (outline in the cover text colour at low opacity, no new colour); the name gets the pack icon in the header.
- **Where the glyphs go**: 🔍 inside the search pill, 📅 the year heading, 📖 从头读起, 🎛️ the filters button, 📷/🎬 the media chips and the document's media box, 🔗 看原文, ℹ️ About, 🌙/☀️ theme. Arrows on 返回 / 更早 / 更晚 are `\u` escapes in the code, not emoji.
- **Tests.** The `DisplaySheet` tests move to the header (each toggle applies at once, is stored, and its label turns to the opposite action; the theme button while on `system` offers the opposite of the system scheme); palette tests gain the tint as a ground and the accent line minimum; backend tests for `emoji` (accepted, ASCII refused, too long refused); glyph usage test. Each new test mutation-verified.

**7e as built (2026-12-09).** *(build)* notes against the details above:

- Source colours are fitted on bg and surface only, not on the tint: fitting them on the tint darkened Yuhan's teal #1E7B72 to #1D776F, and they never sit on a tint. UI text and idol marks are fitted on all three. Light idol text is now #A15917 (was #B0611A); tint #FFE9D5 light / #533417 dark; accent line #FFA553 (1.88:1) / #704319 (2.02:1). All calculated by `palette.ts`.
- The filter sheet's sort lists 最早在前 first, as the results page does; its text-field labels take the legend style.
- The document page's source tag became a pill with the source's dot (as on the result cards); the 4 px left border on a pill read as a stray bracket in the screenshots.
- Verified: backend ruff, format, pytest 340 passed (with the test database); 5 of 5 backend mutants red. Web typecheck, lint, 276 vitest tests, build; 23 of 23 mutants red; no non-ASCII in `web/src` code; no CRLF; `check_tracked.sh`. Screenshots at 390 px, light and dark, on the dev database through `vite preview` + `fanchive serve` (home, 2007 year view, search 忘, a document, About, the filter sheet).
- Yuhan's review of the screenshots (2026-12-09): look approved; on About the source tags (粉丝团 / 百科) should be a bit smaller than the fact values. They were already `--fs-small` (13 px), which read as nearly the same size inside a pill; now `--fs-tag` (11 px at standard text, scales with A+) with a tighter pill. Merged into `dev` on her OK; no phone check wanted before merging.
- Not verified: anything on the iPhone (emoji render in Apple's font there, Segoe on Windows in the screenshots); `:has()` needs iOS 15.4+.

### 9.4 Release v0.1.0 (prepared 2026-12-10)

- Yuhan, 2026-12-10: the zh wording is approved; the app name is the project name, Fanchive (manifest `name` and `short_name`); the README in en and zh gets a short intro to the features, a use guide and the tech stack before the release.
- v0.1.0 is Phase 1: the app runs on one machine (local Postgres, `fanchive serve`, `vite preview`). Nothing is deployed; public hosting is Phase 2 (§11).
- Version 0.1.0 in `backend/pyproject.toml` (also served as the OpenAPI version, so `web/openapi.json` is regenerated) and `web/package.json`. Notes in `CHANGELOG.md`.
- Release steps per CONTRIBUTING.md, each on Yuhan's OK: merge `dev` into `main` with `--no-ff`, tag `v0.1.0`, push `main` and the tag, merge `main` back into `dev`.
- **Open items closed before the release** (Yuhan, 2026-12-10: "do as your recommendation"):
  - mypy: strict on `backend/src/`, in CI (TECH_NOTES "mypy strict"); found the `Source` protocol gap (`own_config()`).
  - Encoding detection: moved to Phase 4 (ROADMAP); no page of either source lacks a declared charset.
  - Mirror long posts and reposts: checked on the loaded data (SOURCES.md); nothing cut, no reposts.
  - **README "Run it locally" run from a fresh clone** (2026-12-10, a clone of `dev` in a scratch folder, its own compose project and empty volume, the dev database stopped meanwhile): migrations from empty, load of both sources (51 + 274 inserted, from copies of the saved crawl runs: the crawl commands themselves were verified on 2026-12-06/07 and not repeated against the live sites), `fanchive serve`, `npm ci`, build, preview; through the preview proxy health 200, search 忘 5 hits, sources 274 + 51, manifest name Fanchive. **Found**: "then change the passwords" broke the setup when only `POSTGRES_PASSWORD` was changed, because both database URLs repeated `change-me` (password authentication failed). `.env.example` now builds the URLs from `POSTGRES_USER`/`POSTGRES_PASSWORD`/`POSTGRES_DB` (`${...}`, expanded by the shell's `. ./.env`; Compose reads the file too and `docker compose config` accepted it); the README says to set `POSTGRES_PASSWORD`. An existing `.env` keeps working unchanged.
  - **Updates on the next launch, verified** (7d left it open): Playwright with Edge on `vite preview`, rebuilding with a marker in between. With the tab open, two reloads still showed the old build while the new worker waited; with every tab closed, the next open showed the new build (reopened at once, after 3 s and after 10 s; and after a browser restart). One run that left the browser's initial blank tab open kept the old build on reopening; cause not pinned down (**unverified**: likely that tab still counted). Not tested on the iPhone.

## 10. Fact-check agent (Phase 3)

Flow for "verify a statement":

1. Extract entities, time range and key terms from the statement (small LLM call or rules).
2. Retrieve with filters: hybrid search, top-k, prefer higher tiers.
3. Ask the LLM for a verdict: `supported` / `contradicted` / `not_enough_evidence`, with **exact quoted spans** and document ids.
4. **Citation check on the server**: every quote must appear verbatim in the cited document. Compare `normalize(quote)` against `text_norm`, since a model often rewrites traditional characters as simplified. Drop any quote that fails and lower the confidence. This blocks made-up citations cheaply.
5. Return the verdict, citations with role labels, and a note when evidence comes only from fan posts.

BYOK: the user's key is sent per request in a header, used once, never stored or logged. Works with any OpenAI-compatible provider (DeepSeek, Qwen, …), reusing the client pattern from rv-simulator.

Guardrails: answer only from the archive; decline to judge private disputes between people; say "not in the archive" rather than guessing.

Evaluation: a labeled set of 50–100 claims (`eval/claims.jsonl`), reporting verdict accuracy and citation precision per model. This is the part to write up.

### 10.1 Phase 3 plan (draft 2026-12-11, open for Yuhan)

**Measured first** (dev database, 2026-12-11, 325 documents; title and text together):

| Source | Documents | Median length | 90th percentile | Longest | Under 10 characters | All text |
|---|---|---|---|---|---|---|
| Weibo (mirror) | 274 | 15 | 48 | 149 | 92 | 6,326 |
| Sina blog | 51 | 57 | 226 | 645 | 7 | 5,703 |

What follows from that:

- **No chunking.** One vector per document (title + text) is enough; the longest is 645 characters. Photo posts with no title and no text get no vector.
- **Semantic search may not help much here.** A third of the Weibo posts are under 10 characters (greetings, one-liners); there is little meaning to embed. Whether hybrid search beats the keyword search we already have is a **measurement**, not an assumption: an eval set comes first, and the vector side ships only if it wins on that set.
- **The whole archive fits in one prompt.** About 12,000 characters, an estimated 10-15k tokens (Chinese runs about 1 token per 1-1.5 characters; **estimate**, to be counted with the provider's tokenizer). So for the agent, "put everything in the prompt" is a real baseline today, and retrieval must earn its place against it. Retrieval is still built, because Phase 4 sources (Weibo 2009-2018, Tieba, media) will not fit.
- **Embedding the whole corpus costs almost nothing**, whatever the model. The live question is only the **query** side: each search's text has to be embedded at request time, on the 2 GB server.

**Embedding model: the choice to make.** Model sizes from the model cards, **unverified** until 3-2 downloads them.

| Option | Where queries are embedded | Fits the 2 GB server | Notes |
|---|---|---|---|
| A. Hosted API (for example bge-m3 on SiliconFlow, or Qwen's embedding API) | provider | yes, nothing to load | a server-side key (our secret, a red line to add); every search sends the query text to a third party; a cost per query (prices **unverified**); search fails when the provider does |
| **B. Small multilingual model on the server** (for example `multilingual-e5-small`, about 118M parameters, through ONNX Runtime) | our server | **likely**, a few hundred MB (**calculation from parameter count**, to be measured with `docker stats`) | no key, no per-query cost, queries stay on our server; weaker than bge-m3 on paper |
| C. bge-m3 on a bigger instance | our server | needs 4 GB or more (about 568M parameters, ~2.3 GB of weights in fp32) | best model on paper; a paid instance change (price **unverified**) |

**Decided (Yuhan, 2026-12-11): B**, the small model on the server. **Recommendation: B, decided by measurement.** In 3-2 the documents are embedded on the laptop by both bge-m3 and the small model, and both are scored on the search eval set. If bge-m3 wins by a wide margin, C or A comes back to you with the numbers. A zh-only model (`bge-small-zh`) is ruled out because the PWA is zh/en and an English query should find Chinese posts.

**pgvector** keeps principle 3 (one database). It needs the `pgvector/pgvector:pg16` image instead of `postgres:16` on the laptop, in CI and on the server, so it gets an ADR (`docs/adr/0002-pgvector.md`, as CLAUDE.md requires for infrastructure) and a migration (`0003`: `embedding vector(N)` plus the model id that made it). At 325 rows an exact scan is fine; no index until a measurement asks for one.

**Batches** (each one: docs first, then code, tests, commit; your OK before the next):

1. **3-1 Eval sets, before any model code.**
   - *Search set*: about 30 queries, zh and en, mixing exact words, paraphrases ("她第一次去北京" for a post that never says 第一次) and English. For each query, the relevant document ids. Claude drafts from the archive; **you check every judgement**.
   - *Claim set*: 60 claims, about a third each `supported`, `contradicted`, `not_enough_evidence`, each with the gold document ids. Labels mean "according to the archive", not "true in real life". Claude drafts them from real posts (never from outside knowledge about 厉娜); **you check every label**. Split 20 dev (for tuning prompts) and 40 test (held out, run only for reported numbers), so the reported numbers are not tuned to.
   - Files `eval/search.jsonl`, `eval/claims.jsonl`, with a schema test that every gold id exists in the loaded data.
   - **3-1 details** (written before the files):
     - Document key: `<source_key>/<external_id>`, e.g. `sina_blog:1282376182/4c6f81f6010007zq`. Not the row `id`: that is a UUID made at insert, different in every database (laptop, test, server). `source_key` contains a colon; neither part contains `/`.
     - `eval/search.jsonl`, one object per line: `id` (`s01`...), `lang` (`zh`/`en`), `kind` (`exact`: the query's words occur in the relevant posts; `variant`: traditional characters or full-width forms; `paraphrase`: same language, other words; `english`: an English query for Chinese posts), `query`, `relevant` (keys, at least one), `note`, `checked`.
     - `eval/claims.jsonl`: `id` (`c01`...), `split` (`dev`/`test`), `lang`, `claim`, `label` (`supported`, `contradicted`, `not_enough_evidence`), `gold` (keys of the posts that settle it: at least one for `supported` and `contradicted`, none for `not_enough_evidence`), `near` (posts on the topic that do not settle it: the traps), `note`, `checked`.
     - `checked` is `false` until Yuhan has read that line and agrees; she flips it (or corrects the line). 3-5 refuses to run on a file with an unchecked line.
     - **A label says what the archive can show, not what is true in the world** (Yuhan's review, 2026-12-11). A claim known to be false stays `not_enough_evidence` when no post contradicts it, because the fact-check may only answer with a quote it can cite (citation check below). Such claims test that the model does not answer from its own knowledge; the real fact goes in `note`, with its source. Yuhan's review: 87 lines right as drafted; c45, c47, c48 and c49 are false in the world (notes), kept `not_enough_evidence`; she agreed with this rule the same day, so all 91 lines are checked.
     - Counts: 20 claims per label; dev 7 supported, 7 contradicted, 6 not-enough-evidence, test the rest. No post is gold for both a dev and a test claim, so prompt tuning on dev cannot learn the test answers.
     - Left out on purpose: the posts about money lent to a friend (2026-11-16), the harassment denial (2026-11-30) and the one on having children (2020-06-07). They are about her private life and disputes; a fact-check demo should not make claims about them.
     - Checks: a unit test (in CI, no database) loads both files through the same loader the eval will use and checks the format, the counts and the split rule. Whether every key exists needs the real data, which CI does not have: `fanchive eval check` asks `$DATABASE_URL` and exits 1 on a missing key (run on the laptop; its query is covered by an integration test).
2. **3-2 Embeddings and hybrid search.**
   - ADR, image change, migration 0003, `fanchive embed` (fills vectors for rows whose text or model changed; same idempotence rule as `load`).
   - Search gains a `semantic` sort for free-text queries: the keyword list (documents matching any query term, by matched-term count) and the vector list (cosine, top 50) fused by **reciprocal rank fusion** (`1/(60 + rank)` summed over the two lists). Filters (years, sources) apply to both lists. The existing keyword and regex search stays exactly as it is.
   - `fanchive eval search` prints recall@10 and nDCG@10 for keyword, vector and hybrid, for each model. Numbers, no pass/fail verdict.
   - Your call after the numbers: ship hybrid, and with which model.
   - **3-2 details** (written before the code, 2026-12-11; Yuhan said "go ahead with 3-2" after the red lines were listed: read as her OK for the ADR, the image change on the laptop and in CI, migration 0003 and the new dependencies; pushing and the server stay separate OKs):
     - **Image** `pgvector/pgvector:0.8.7-pg16-trixie` in `docker-compose.yml`, CI and `docker-compose.prod.yml` (ADR 0002). Checked before the swap: the same Postgres 16.16 and glibc 2.41 as the `postgres:16` image in use, so the dev volume is reused as it is (a glibc change would reorder `en_US.utf8` text and corrupt text indexes). pgvector 1.0.0 is skipped: three days old. The server keeps `postgres:16` until the next deploy, which is its own OK.
     - **Migration 0003**: `CREATE EXTENSION IF NOT EXISTS vector`, then table `embeddings`: `document_id` (FK to `documents`, `ON DELETE CASCADE`), `model` (a spec name, e.g. `e5-small`), `input_sha256`, `embedding vector`, `embedded_at`; primary key `(document_id, model)`. A separate table, not a column on `documents`, so several models live side by side for the comparison. The column has no fixed dimension (384 and 1024 both fit); the dimension is checked in code. An untyped column cannot carry an HNSW index; at 325 rows an exact scan is the right plan anyway, and an index later is a per-model expression index (`(embedding::vector(384)) WHERE model = ...`).
     - **Models**, in `embed/specs.py`, each pinned to a Hugging Face commit and to the SHA-256 of every file it needs (the same pin-by-hash as `archive.json`): `e5-small` (`intfloat/multilingual-e5-small`, 384 dimensions, mean pooling, prefixes `query: ` / `passage: `, 512 tokens), `minilm-l12` (`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, 384, mean pooling, no prefix, 128 tokens), `bge-m3` (`BAAI/bge-m3`, 1024, CLS pooling, no prefix, 8192 tokens; laptop only, as decided). All three ship ONNX exports in their own repos; fp32 files (470 MB, 470 MB, 2.27 GB). The quantised int8 files are for the server question later, measured then.
     - **Runtime**: `onnxruntime` and `tokenizers` (new dependencies), plus `numpy` declared because the code imports it. Not `sentence-transformers` (it pulls PyTorch, well over a gigabyte, too much for the 2 GB server), not `fastembed` (it hides pooling and prefixes, which are exactly what differs between these models). The encoder is about 60 lines: tokenise, run, pool over the attention mask, L2-normalise. Vectors are stored normalised, so cosine distance is `1 - dot product`.
     - **`fanchive models fetch NAME`** downloads a spec's files into `<data-dir>/models/<name>/` (`data/` stays git-ignored) through httpx, and refuses a file whose SHA-256 differs from the pin. Hugging Face is a model host, not a crawled platform; CI never downloads.
     - **What is embedded**: title and text joined by a newline, in their display form (`text`, not `text_norm`: folding to simplified, lower-case text would give the model a text it was not trained on). A document with neither gets no row. `input_sha256` is the hash of that string.
     - **`fanchive embed --model NAME`** (one transaction): embeds the documents with no row for that model or a different `input_sha256`, deletes rows whose document now has no text, prints inserted / updated / unchanged / deleted, how many inputs were cut at the token limit, and the time. Same idempotence rule as `load`: a second run changes nothing.
     - **Hybrid ranking**, `search/hybrid.py`, for one free-text query plus the filters of `SearchQuery` (years, sources; the keyword fields are not used): the *keyword list* is the query through `normalize()`, split on spaces, documents matching any term, ranked by how many terms they match, then newest; the *vector list* is the query embedded with the query prefix, ranked by cosine distance; each capped at 50; fused by RRF, `1/(60 + rank)` summed, ties by newest. A Chinese query has no spaces, so its keyword list is the whole query as one term; that is today's behaviour, kept on purpose.
     - **Not in this batch** *(changed from the plan above)*: the `semantic` sort in the API and the PWA, and the model on the server. They wait for your call on the numbers, because that call decides whether the server loads a model at all.
     - **`fanchive eval search --dir ../eval --model NAME ...`**: for each model, recall@10 and nDCG@10 (binary relevance) for keyword, vector and hybrid, over all 31 queries and per kind (exact, variant, paraphrase, english). The keyword column does not depend on the model and is printed once. Numbers, no verdict. Also printed: the mean time to embed one query, per model (**measured on the laptop**, not the server). *(build)* Peak memory is measured by a separate scratch run with `psutil` (not a dependency), results below.
     - **Tests**: CI has no model files. The encoder is tested with a tiny tokenizer built in the test and a fake ONNX session (pooling, mask, prefix, normalisation, truncation count); download with httpx's mock transport (hash refused, partial file removed); RRF and the metrics on hand-worked examples; the SQL (vector order, filters, embed idempotence, cascade) on the test database with made-up vectors. One test runs the real e5-small and MiniLM models (`pytest -m models`, local only, **not in CI**): a Chinese query is closer to the Chinese post that answers it than to an unrelated one. *(build)* It is deselected by default (`addopts -m "not models"`) and fails, not skips, when the files are missing.
   - **3-2 results** (dev database, 325 documents, 324 with text; laptop: Intel Core Ultra 9 285H, Windows; 2026-12-11). `fanchive eval search` on the 31 checked queries, top 10:

     | Ranking | all (31) | exact (15) | variant (2) | paraphrase (9) | english (5) |
     |---|---|---|---|---|---|
     | keyword (today's search) | 0.52 / 0.54 | 0.90 / 0.93 | 1.00 / 1.00 | 0.08 / 0.11 | 0.00 / 0.00 |
     | vector e5-small | 0.87 / 0.78 | 0.93 / 0.90 | 0.88 / 0.58 | 0.86 / 0.80 | 0.69 / 0.50 |
     | **hybrid e5-small** | **0.89 / 0.84** | 0.97 / 0.97 | 1.00 / 1.00 | 0.86 / 0.80 | 0.69 / 0.49 |
     | vector minilm-l12 | 0.54 / 0.52 | 0.56 / 0.50 | 0.00 / 0.00 | 0.58 / 0.59 | 0.64 / 0.67 |
     | hybrid minilm-l12 | 0.79 / 0.76 | 0.93 / 0.89 | 1.00 / 0.80 | 0.58 / 0.59 | 0.64 / 0.65 |
     | vector bge-m3 | 0.78 / 0.73 | 0.91 / 0.86 | 0.62 / 0.34 | 0.71 / 0.72 | 0.61 / 0.54 |
     | hybrid bge-m3 | 0.83 / 0.82 | 0.95 / 0.96 | 1.00 / 0.95 | 0.71 / 0.72 | 0.61 / 0.52 |

     Each cell is recall@10 / nDCG@10, mean over the queries of that kind.

     | Model | Embed 324 docs | One query | Memory after one query | Peak while loading | Files |
     |---|---|---|---|---|---|
     | e5-small (fp32) | 2.5 s | 3-4 ms | 776 MiB | 1137 MiB | 470 MB |
     | minilm-l12 (fp32) | 1.8 s (7 cut at 128 tokens) | 4-5 ms | 777 MiB | 1138 MiB | 470 MB |
     | bge-m3 (fp32) | 21.8 s | 28 ms | 1487 MiB | 1499 MiB | 2.27 GB |

     What the numbers say, and do not say:
     - Hybrid with e5-small finds 0.89 of the relevant posts in the top 10, against 0.52 for today's search; paraphrase queries go from 0.08 to 0.86, English from 0 to 0.69. Exact queries do not get worse (0.90 to 0.97): RRF keeps the keyword hits.
     - **e5-small beats bge-m3 here**, against the paper ranking. 31 queries is a small set: one query is about 0.03 of the overall mean, so 0.89 against 0.83 is about two queries. The set was drafted by Claude and checked by Yuhan, not built for a model comparison. Read it as "bge-m3 is not clearly better", which settles the plan's question: options A and C do not come back.
     - MiniLM alone misses both variant queries (traditional characters) and 9 queries in all; ruled out.
     - Read by hand (scratch script, e5-small, four queries): for COVID pandemic the vector list has three of the five 疫情 / 口罩 posts in its top 4; for 海地地震 the one relevant post is first. The one total miss, s29 "first livestream", gets other livestream posts but not the first one. A post that is only the emoji 🐈 comes first for two English queries: near-empty texts sit close to everything (*hubness*); a minimum text length for the vector list is a later fix, measured on this set.
     - **Memory is the open problem for the server.** e5-small in fp32 takes about 0.75 GiB after loading and briefly 1.1 GiB while ONNX Runtime prepares the graph. On the 2 GB server, next to Postgres, the API and Caddy, that is too close. The repo's int8 file (118 MB) should take a fraction of that; it has to be measured, for memory and for the same eval numbers, before it can ship (**unverified**). Laptop numbers on Windows; the server is Linux on x86-64.
   - **For Yuhan after 3-2:** (1) ship hybrid with e5-small (recommended); (2) next step 3-2b: measure the int8 e5-small on the same set and its memory, then wire the `semantic` sort into the API and PWA and deploy (the image change on the server, migration 0003 there, a model file on the server: each a red line).
   - **Decided (Yuhan, 2026-12-11):** "all approved with your recommendation": hybrid with e5-small ships, 3-2b starts; `dev` pushed. Server steps still need her OK each when they come.
   - **3-2b details** (written before the code, 2026-12-11):
     - **Step 1, the gate: `e5-small-int8`**, a new spec: same repo, revision and tokenizer as `e5-small`, model file `onnx/model_qint8_avx512_vnni.onnx` (118 MB, SHA-256 from the Hugging Face file list). Its vectors are stored under its own name, never mixed with fp32 ones. Measured on the laptop like 3-2: the same eval and the same memory script. Rule fixed now, before the numbers: int8 ships if hybrid recall@10 is within 0.03 (one query) of fp32 and memory after loading is under 400 MiB; otherwise the numbers go to Yuhan before anything else is built. The file name says AVX-512 VNNI: that is the CPU it was tuned for, not one it needs (ONNX Runtime runs the int8 ops on any x86-64), but results on a CPU without VNNI can differ slightly, so the server check repeats a few queries there (**unverified** until then).
     - Steps 2-4 (API `semantic` sort, PWA, server deploy) are written here after step 1's numbers: see "Step 2 details" below.
   - **3-2b step 1 results** (laptop, dev database, 2026-12-11). **int8 fails the quality rule; the memory problem turned out to be mostly the tokenizer.**

     | e5-small variant | hybrid all (31) | paraphrase (9) | english (5) | One query | Memory after 3 queries | Peak |
     |---|---|---|---|---|---|---|
     | fp32 (3-2) | 0.89 / 0.84 | 0.86 / 0.80 | 0.69 / 0.49 | 5.0 ms | 776 MiB | 887 MiB |
     | int8 (`e5-small-int8`) | 0.84 / 0.82 | 0.76 / 0.74 | 0.57 / 0.43 | 2.4 ms | 443 MiB | 456 MiB |

     - int8 hybrid recall@10 is 0.05 below fp32 (rule: at most 0.03); vector-only drops 0.87 to 0.78. It does not ship under the rule.
     - Turning off ONNX Runtime's memory arena, or lowering its graph optimisation level, changes nothing for fp32 (776 MiB in all five runs): the weights are held once.
     - **Where the memory goes** (measured): Python 17 MiB, `import onnxruntime` 33 MiB, **loading `tokenizer.json` 251 MiB**, then the weights. The same tokenizer ships in the repo in its original form, `onnx/sentencepiece.bpe.model` (5 MB, SHA-256 `cfc8146a...`): loaded through the `sentencepiece` package it takes **41 MiB**. With the XLM-R id mapping (`<s>` 0, `<pad>` 1, `</s>` 2, `<unk>` 3, every other piece = sentencepiece id + 1) it gives the same ids as `tokenizer.json` for 355 of 356 inputs (every document with the passage prefix, every eval query with the query prefix). The one difference is `"passage: "` alone (the empty-text post): `tokenizer.json` keeps a trailing space token. That input is never embedded.
     - **Calculated, not measured:** fp32 with the sentencepiece tokenizer is about 776 − 251 + 41 ≈ 566 MiB; int8 with it about 233 MiB.
     - The server's free memory next to Postgres, the API and Caddy has never been measured (needs an SSH session).
   - **For Yuhan after step 1** (the rule says the numbers come to you before more is built):
     1. **Recommended: fp32 e5-small with the sentencepiece tokenizer.** Full quality (0.89). New dependency `sentencepiece` (1.6 MB wheel). The encoder does the id mapping, truncation and padding itself (about 30 lines); a local test (`-m models`) checks that both tokenizers give the same ids on every document and query, and memory is measured again before the deploy.
     2. int8 with the sentencepiece tokenizer: about 233 MiB, recall 0.84.
     3. fp32 as it is (776 MiB), if the server turns out to have room.
     - An SSH session to read `free -m` and `docker stats --no-stream` on the server (read only), so the choice rests on the server's real numbers.
   - **Decided (Yuhan, 2026-12-11):** option 1, fp32 e5-small with the sentencepiece tokenizer; `dev` pushed through 0483bfd; one read-only SSH session.
   - **Server memory** (read-only SSH, 2026-12-11 11:35 UTC, measured): total 1905 MiB, **available 1248 MiB**, no swap. Containers: API 70 MiB, Postgres 46 MiB, Caddy 11 MiB. So the calculated ≈566 MiB for the model would leave about 680 MiB; the 776 MiB as it was, with its 1.1 GiB loading peak, would not have fitted safely. No swap means running out of memory kills a process rather than slowing it down: the deploy step sets a memory limit on the API container (step 4). The backup log shows only the three manual runs; the first nightly cron (2026-12-12 03:15 UTC) has not run yet.
   - **Step 1b details: the sentencepiece tokenizer** (written before the code, 2026-12-11):
     - Spec field `tokenizer_kind`: `"hf"` (a `tokenizer.json` through `tokenizers`, as now) or `"xlmr-sentencepiece"` (a `.model` file through the `sentencepiece` package, with the XLM-R id mapping). `e5-small` switches to `onnx/sentencepiece.bpe.model` (5 MB, same commit, SHA-256 pinned) and `xlmr-sentencepiece`. `e5-small-int8` inherits it. MiniLM and bge-m3 stay `hf`.
     - **The spec name stays `e5-small`:** the ids are the same, so the vectors are the same, and the stored ones stay valid. That claim is what the models test checks (below), not an assumption.
     - `e5-small` keeps `onnx/tokenizer.json` in its files as `reference_tokenizer`: never loaded by the encoder, only by the models test. 17 MB on disk, no memory.
     - The encoder takes a small tokenizer interface (`encode_batch(texts) -> ids, mask, truncated count`) with two implementations. The sentencepiece one: `sp.encode(text)`, map every id (`<unk>` 0 → 3, others +1), cut to `max_tokens − 2`, wrap in `<s>` (0) … `</s>` (2), pad with `<pad>` (1) to the batch's longest row, mask 1 for real tokens. A text counts as truncated when it had more than `max_tokens − 2` pieces.
     - Unit tests (no model files): the mapping, truncation at the limit and one past it, padding and mask, the truncated count. They use a fake `sp` object with fixed ids: the mapping is ours, the piece splitting is the package's (and the models test covers it on the real file).
     - Models test (`-m models`, local): both tokenizers give the same ids, and both encoders vectors within 1e-6, on every eval query (query prefix), every claim and a set of edge texts (passage prefix): a long text over 512 tokens, traditional characters, emoji only, English, mixed with URLs, full-width punctuation. One-off check on the dev database too (scratch, every document): ids equal, then `fanchive embed --model e5-small` reports 324 unchanged.
     - Memory measured again on the laptop with the same script (after loading and after 3 queries, and the peak). Rule fixed now: under 600 MiB after loading, or the numbers go back to Yuhan.
     - New dependency `sentencepiece` (runtime). `tokenizers` stays (MiniLM, bge-m3, the reference check).
   - **Step 1b results** (laptop, 2026-12-11). **Passes: 561 MiB after loading, same vectors.**
     - Memory (`load_encoder`, three runs): 560-561 MiB after loading, 561-563 after 3 queries (rule: under 600; calculated beforehand: 566). **The loading peak stays at 923 MiB**: ONNX Runtime alone peaks at 876-877 MiB while it loads the 470 MB file, with graph optimisation off, prepacking off or the arena off alike. On the server (1248 MiB available, no swap) that peak is the number to watch; step 4 measures it there.
     - Ids: the same as `tokenizer.json` on all 324 dev-database documents with a stored vector, and in the models test on 31 queries, 60 claims as queries and as passages, and 8 edge texts (a text over 512 tokens, cut at the same place).
     - Vectors: the new encoder against the stored e5-small vectors, all 324 documents: max absolute difference 0. So the stored vectors stay valid and the eval numbers of 3-2 (0.89 / 0.84) stand. (A rerun of `fanchive embed` reporting "unchanged" would *not* have shown this: it compares input hashes, not vectors. The design above said it would; corrected here.)
     - Tests: 11 of 11 unit mutants red, 2 of 2 on the models tests.
   - **Decided (Yuhan, 2026-12-11):** "push to dev and continue. all approved with your plan": 520f6c3 pushed; steps 2-4 written below, steps 2 and 3 built on the laptop. Every server action in step 4, and the v0.4.0 release, still need her OK each.
   - **Step 2 details: the `semantic` sort in the API** (written before the code, 2026-12-11):
     - **Query**: `SearchQuery` gains `q` (the free text as typed, trimmed, 1-200 characters, refused when `normalize()` leaves nothing) and the sort value `semantic`. Rules, checked in the model so the API and any later caller get the same answer: `sort=semantic` needs `q`; `q` needs `sort=semantic` (ignoring it would widen the query without a word); with `semantic`, `all` / `any` / `not` / `regex` are refused (hybrid ranking takes filters only). Years, sources, platform, role and lang filter both lists, as in 3-2. Why a new `q` and not the `all` terms: those are already folded (simplified, lower-case), and the model was measured on the text as typed.
     - **Ranking**: `search/hybrid.py` as measured in 3-2 (keyword list and vector list, 50 each, RRF), then **cut to the top 50**. The vector list always has 50 entries, however unrelated, so there is no "number of matches" here: `total` is the length of the ranked list (at most 50), and the PWA says so (step 3). A distance cutoff that would drop unrelated posts is not built: it needs a measurement on the eval set first (`docs/PROPOSALS.md`).
     - **Page**: the ranked ids are sliced by `page` / `page_size`, then the rows of that page are read with the same columns as a keyword search and put back in rank order. Highlights: the occurrences of the query's normalized terms (`query_terms`), as a keyword search marks its terms; a post found only by the vector list shows its first 80 characters with no mark. Same transaction and statement timeout as every search; the query is embedded before the transaction opens (3-5 ms on the laptop).
     - **The model in the API**: env `SEMANTIC_MODEL` (a spec name from `embed/specs.py`; unset = off) and `MODELS_DIR`. `fanchive serve` loads the encoder **at startup**, so the loading peak happens at boot, where the memory limit is tested by the deploy, not on a visitor's first search. It refuses to start when the model files are missing or the wrong size, when `MODELS_DIR` is missing, or when the database has **no** vector for that model (a deploy that skipped `fanchive embed` would otherwise serve keyword-only results that look like hybrid ones). Documents loaded later without a vector are only counted in the startup log; `fanchive embed` follows every `load` from now on (CLAUDE.md Commands). `create_app()` takes the encoder as an argument, so tests pass a fake one.
     - **Off**: with no model loaded, `sort=semantic` answers 503 `{type: "semantic_unavailable"}`, a new value in the 503 body's `type`. Keyword and regex search do not change at all.
     - Rate limit and caching as for every search (same bucket, `public, max-age=60`). No search text is logged.
     - Tests (CI, no model files): the query rules; settings; the route with a fake encoder on the test database (rank order, the cap at 50, a page past the end, filters, highlights, 503 when off); the startup checks. Each mutation-verified. One local `-m models` run through the real encoder: a paraphrase query from the eval set finds its post on page 1.
   - **Step 2 results** (laptop, dev database, 2026-12-11). **Built and checked.**
     - Code: `SearchQuery.q` and `sort=semantic` (`search/query.py`), `search()` takes the encoder (`search/service.py`), `api/semantic.py` (startup checks, `VectorCounts`), `SEMANTIC_MODEL` / `MODELS_DIR` (`api/settings.py`), 503 `semantic_unavailable`. *(build)* The comparison "which documents need a vector" moved out of `fanchive embed` into `embed/store.py` `plan()`, so the startup check and `embed` use one rule.
     - Tests: pytest 505 passed with the test database (13 new on the database, plus unit tests for the query rules and the settings); 20 of 20 mutants red (the cut at 50 survived first: in the test only the vector list had entries, and it stops at 50 by itself; the test now makes the two lists hold more than 50 together).
     - Real server (`fanchive serve` with `SEMANTIC_MODEL=e5-small`): startup prints 324 documents with a vector, 0 without; s04, s07, s08 and s10 from the eval set find 4/5, 2/3, 3/3 and 4/5 of their posts in the top 10; `q` without `sort=semantic` is a 422; keyword search unchanged. *(build)* This live run replaced the planned `-m models` test: that test would need the dev database, which the models tests do not use; the 3-2 eval already scores the same functions.
     - Time per request (laptop, **measured**): a semantic search 50-110 ms, a keyword search 14 ms. Inside: embedding the query 16-24 ms (the 3-5 ms of 3-2 was a warm loop of 31 queries, not one request), keyword list 10 ms, vector list 5-19 ms. To measure again on the server in step 4.
   - **Step 3 details: the PWA** (written before the code, 2026-12-11):
     - **The home search box sends `q=<text>&sort=semantic`** in API mode. *This reverses the 2026-12-09 choice* (box searches newest first), because of 3-2: with newest first, a paraphrase or English query finds nothing (recall 0.08 and 0) and the visitor never learns the better ranking exists. Flagged to Yuhan; one line to turn back.
     - **Sort control** on the results page: 相关 / 最早 / 最新 when the query has text. From 相关 to 最早 or 最新: `q` becomes `all` terms (split on spaces, as the box does today). From 最早 / 最新 to 相关: offered only when the query has `all` terms and no `any` / `not` / `regex`; the terms joined by a space become `q`. A year view with no text has no 相关.
     - **Count line** for 相关: "按相关度排列的前 N 条" / "Top N by relevance", never "N 条结果": the 50 are a ranking, not matches. The per-source shares stay (they describe the same list).
     - **Filter sheet**: 相关 joins the sort choices when the query has text; while it is chosen, the any / not / regex fields are hidden with a line saying they work with 最早 / 最新 only.
     - **Errors**: `semantic_unavailable` gets its own state ("按相关度排序暂时不可用") with a link to the same search 最新 first: visible, not a silent switch.
     - **Static mode**: no change (no search box, no 相关; `static.ts` already refuses `q` and `sort=semantic` as unknown).
     - zh texts drafted by Claude, **for Yuhan to review** before the release. Tests: url round trips (`q`, `semantic`, the two conversions), the sheet, the count line, the error mapping, each mutation-verified; screenshots at 390 px on the dev database with the real model.
   - **Step 3 results** (laptop, dev database, 2026-12-11). **Built and checked.** Yuhan confirmed the box default change ("all approved", 2026-12-11).
     - Code: `search/url.ts` (`q`, `semantic`, `withText()`, `withSort()`, `canRank()`, `fieldText()`; `plainYear()` treats `q` as narrowing), `Results.tsx` (three orders, ranked count line, `q` errors under the bar, the `semantic_unavailable` link), `FilterSheet.tsx`, `api/errors.ts`, `layout/ErrorCard.tsx`, zh/en texts.
     - *(build)* **The sheet offers 相关 more widely than the results bar.** The bar offers it only when nothing would be dropped (`canRank()`); the sheet offers it whenever the query has text, because there the visitor sees any / not / regex disappear with the note before pressing 应用. Apply then drops them.
     - *(build)* **Empty text in the bar while ranked** gives everything oldest first, the same as an empty home box: `q` cannot be empty.
     - zh texts drafted by Claude, for Yuhan's review before v0.4.0: 最相关在前 (sort label), 按相关度排列的前 {n} 条, 按相关度排序暂时不可用 / 服务器现在只能按日期排列结果。 / 改为最新在前，搜索同样的词, and the sheet note “包含任一词”“排除词”和正则表达式只在按日期排序时可用。
     - Verified: web typecheck, lint, 328 vitest tests (316 before), `vite build`; 26 of 26 mutants red (scratch script; a run that hit the vitest setup flake was retried, up to 3 times); no non-ASCII in `web/src` code; no CRLF; `check_tracked.sh`. Real app: `vite preview` + `fanchive serve` with e5-small, Playwright driving Edge at 390 px, light and dark. The home box with 她的狗 sends `q=她的狗&sort=semantic` and shows "按相关度排列的前 50 条", with a post about dogs first. 最新在前 turns it into `all=她的狗`, which finds 0: the case the change is for. COVID pandemic ranks a 2020-07-22 post first. The sheet hides the word fields under 相关. The unavailable state was answered by a faked 503 (the real API had the model on). No 4xx or 5xx otherwise.
     - Seen: after the first few relevant posts, the ranking fills the 50 with weak matches (for 她的狗: 伏天不浮躁, a [心] photo post). This is the open question in PROPOSALS "A distance cutoff for the semantic sort"; nothing changed for it.
   - **Step 4 plan: the server** (each numbered action is Yuhan's OK; nothing here runs before she gives it):
     1. **Measure on the laptop first, in the real image**: build `backend/Dockerfile`, run `fanchive embed` in it against the dev database, and read the container's `memory.peak` (cgroup v2): the Linux loading peak, before touching the server.
     2. **Backup and image change** on the server: `deploy/backup.sh`, then check that `pgvector/pgvector:0.8.7-pg16-trixie` has the same Postgres minor and glibc as the server's running `postgres:16` (the laptop check of 3-2 does not carry over: the server pulled its image on another day); swap only if both match.
     3. **Deploy the tag** with `SEMANTIC_MODEL` unset (the API stays as light as today): migration 0003 (`alembic upgrade head`), `fanchive models fetch e5-small` into `/opt/fanchive/data/models` (a host folder, mounted read-only into the API container), `fanchive embed --model e5-small` as a one-off container, reading its `memory.peak`.
     4. **Turn it on**: `SEMANTIC_MODEL=e5-small` and `mem_limit` on the API container = the measured peak plus a margin, provided Postgres, Caddy and the system keep at least 200 MiB. If the numbers do not fit, they come back to Yuhan (options then: a 1 GB swap file, a system change and a red line; or int8 at recall 0.84). Check: `free -m`, `docker stats`, a few eval queries against the live API, and the same queries' vectors against the laptop's (the CPU differs).
     5. **Release v0.4.0** (`release.sh`, tag, Pages run): the PWA with 相关 goes live only after the server answers `sort=semantic`. Rollback: unset `SEMANTIC_MODEL` and restart the API; box searches then show the `semantic_unavailable` state with its link until the PWA is rolled back too.
   - **Step 4 action 1 results (2026-12-11, laptop, the real image).** `backend/Dockerfile` built as is; Docker Desktop's WSL2 kernel 6.18, cgroup v2; every number read from the container's own `/sys/fs/cgroup/memory.peak` / `memory.current` (measured, not estimated).
     - `fanchive embed --model e5-small` on a scratch copy of the dev database with e5-small's vectors removed (all 324 to encode, 1 without text): **peak 935 MiB**, encoding 5.4 s, 11 s in all. The models folder is mounted at `<data-dir>/models` (`embed` has no `--models-dir`; the plan's one-off container passes `--data-dir`).
     - `fanchive serve` with `SEMANTIC_MODEL=e5-small`: **loading peak 941 MiB, then 616 MiB steady**; ten semantic queries 15-113 ms, peak unchanged.
     - Vectors made in the image equal the laptop's stored ones (324 of 324, max difference 0). Same CPU, so this says nothing yet about the server's CPU (action 4 still checks).
     - Fit on the server (**calculation**, from the 2026-12-11 read-only session: 1248 MiB available with the API at 70 MiB): the API with the model peaks at 941, leaving about 1248 + 70 − 941 ≈ 377 MiB available at the loading moment, above the 200 MiB rule. A `mem_limit` of 1100 MiB (peak + 159) would leave about 218 MiB if the API ever grew to it. The one-off `embed` runs while the API is still model-free. The server's own `memory.peak` in action 3 replaces these numbers.
     - **Found: ONNX Runtime sends telemetry to Microsoft on Linux.** The 1.32 wheel ships a 1DS client; importing it prints `Failed to persist telemetry device ID`. Packet capture of a container that loads e5-small and runs it once (`nicolaka/netshoot` `tcpdump` in the container's network namespace, 60 s): a DNS lookup of `mobile.events.data.microsoft.com` and 17 packets to its address on port 443. The same run with `ORT_DISABLE_TELEMETRY=1`: no traffic at all. Nobody chose to have the server report to a third party, so `load_encoder()` (the only place that imports `onnxruntime`) sets `ORT_DISABLE_TELEMETRY=1` before the import; a test checks the variable is set when the import runs; the capture is rerun on the rebuilt image.
   - **Step 4 action 2 results (2026-12-12, server, Yuhan's OK).** First nightly cron backup ran at 03:15 UTC (98991 bytes, `cron.err` empty). Backup by hand before the change (07:46 UTC, 98991 bytes; copy at `~/backups-pre-pgvector.dump`, outside the 7-kept rotation). Image check: running `postgres:16` and `pgvector/pgvector:0.8.7-pg16-trixie` are both Postgres 16.16 on Debian trixie with glibc 2.41 (Debian patch level deb13u5 vs deb13u4; Postgres records the collation version as `2.41` for both). Swapped: `/opt/fanchive` checked out at `dev` 3e75727 (the only change to the deploy files since v0.3.0 is the image line), `up -d --no-deps --wait db`; the API container was not rebuilt and still runs v0.3.0 (`DEPLOYED_COMMIT` says so). After: 325 documents, `alembic_version` 0002, `vector` 0.8.7 available (not installed: migration 0003 does that in action 3), `datcollversion` 2.41, no collation warning in the db log; `free -m` 1252 MiB available. *(build)* **Found:** the first search after the restart answered 503: the API reused a pooled connection that Postgres had closed (`AdminShutdown`); the next ones answered 200. Fix: `pool_pre_ping` in `make_engine()` (section 4.3 "Connection"), takes effect on the server with the API rebuild in action 3.
   - **Compose for the model (2026-12-12, before action 3).** In `docker-compose.prod.yml`, service `api`: volume `./data/models:/data/models:ro` (host folder `/opt/fanchive/data/models`, git-ignored); `DATA_DIR=/data` and `MODELS_DIR=/data/models`, so `fanchive embed --model e5-small` and the API read the same folder with no flags; `SEMANTIC_MODEL: ${SEMANTIC_MODEL:-}` from `.env.prod` (empty = model off, the API as light as today); `mem_limit: ${API_MEM_LIMIT:-1100m}` (the laptop's 941 MiB peak + 159; action 4 sets it from the server's own peak). `deploy/env.example` gets both variables, commented. The one-off commands, run from `/opt/fanchive` (`C` = the compose command):
     - **before the first `up` with this compose file**: `mkdir -p data/models` as `ubuntu` (otherwise Docker creates the missing bind-mount source as root and the fetch cannot write; *(build)* happened on the server, fixed with `sudo chown ubuntu:ubuntu data data/models` while both were empty);
     - fetch, the only step that writes the folder, as the `ubuntu` user, into a **separate** writable mount (a `-v` on the same target as the service's `:ro` mount stays read-only, *(build)*): `$C run --rm --no-deps --user "$(id -u):$(id -g)" -v "$PWD/data/models:/fetch/models" api fanchive models fetch e5-small --data-dir /fetch`;
     - migration: `$C run --rm api alembic upgrade head`;
     - embed with its peak: `$C run --rm api sh -c 'fanchive embed --model e5-small; cat /sys/fs/cgroup/memory.peak'`.
     A unit test reads the compose file: the folder `MODELS_DIR` names is a read-only mount of the api service, and `DATA_DIR/models` is that folder.
     Checked on the laptop with a throwaway copy of the prod stack (`-p fanchiveprod`, `db` + `api`, removed after with its volume): `alembic upgrade head` in the image ran 0001 → 0003; `embed` found the models through `DATA_DIR` alone; writing into the mount fails (read-only file system); `mem_limit` reaches the container (`memory.max` 1153433600, also for `run` containers). Loading alone peaked at **975 MiB** here (935 with all 324 posts encoded earlier): the loading peak varies by about 40 MiB between runs, so 1100m leaves about 125 MiB, not 159. With `SEMANTIC_MODEL=e5-small` on an empty database `serve` starts, as designed (the refusal needs posts without any vector). Unit tests: 5 of 5 compose mutants red. **Not verified**: the fetch command's `--user "$(id -u):$(id -g)"` (Docker Desktop on Windows maps users differently; first run on the server).
   - **Step 4 action 3 results (2026-12-12, server, Yuhan's OK).** Backup first (10:05 UTC, 98991 bytes; copy `~/backups-pre-0003.dump`). `/opt/fanchive` at `dev` 1e526d0, `up -d --build --wait`: all healthy, API `mem_limit` 1153433600 (1100 MiB), `SEMANTIC_MODEL` unset (`.env.prod` unchanged), health 200. Fetch: 3 files, all match their pins, 7.7 s, 470 MiB on disk (after the two *(build)* fixes above; the `--user` form works on the server). `alembic upgrade head`: 0002 → 0003. `embed`: 324 inserted, 1 without text, 17.4 s (laptop 5.4 s), **peak 962 MiB**; a rerun (load only, 324 unchanged) **peak 980 MiB**; `memory.max` 1153433600 in the one-off container. Server CPU Intel Xeon Platinum 8259CL: its vectors equal the laptop's within float rounding (324 of 324, max difference 8.5e-8, lowest cosine 0.99999999999994). After: `free -m` 1233 MiB available. Note: cgroup `memory.peak` counts the page cache of the 470 MB model file read at load, which the kernel can reclaim under the cap, so it overstates what must fit; with 1100 MiB the measured peak leaves about 120 MiB.
   - **Step 4 action 4 results (2026-12-12, server, Yuhan's OK).** `.env.prod` copied to `~/env.prod.pre-semantic` (mode 600), then `SEMANTIC_MODEL=e5-small` appended; `up -d --wait api`; the log says `semantic sort on (e5-small): 324 documents with a vector, 0 without`. Memory read **from the host** (`/sys/fs/cgroup/system.slice/docker-<id>.scope/`): with the 1100 MiB cap, loading peaks 1070, 1048, 1040 MiB over three starts (two by `restart`, each back in 7 s); `memory.events` `max 0`, `oom_kill 0` (the cap was never reached). 30-60 MiB was too thin, so `API_MEM_LIMIT=1150m` (the plan's margin; the rest keeps about 1905 − 1150 − 551 ≈ 204 MiB, **calculation**, the 551 from `free -m` with the model off): loading peak 1057 MiB, steady 666 MiB (613 MiB anon at the first start); `free -m` 723 MiB available; Postgres 33, Caddy 13 MiB. Compose default and `deploy/env.example` now say 1150m. Live check: all 31 eval queries with `sort=semantic` give the **same top 10 on the live API as on the laptop** (310 of 310), median 79 ms, max 216 ms from the laptop in Sweden (network included). *(build)* **Trap:** `docker exec <api> cat /sys/fs/cgroup/memory.peak` read 35 MiB while the host read 1070 MiB for the same container (the `run` containers' own readings in action 3 looked right); cause unknown, host readings used from here on. The live PWA (v0.3.0) does not send `sort=semantic` yet: visitors see no change until action 5. Rollback: delete the two lines from `.env.prod` (or restore the copy) and `up -d --wait api`.
   - **Step 4 action 5: v0.4.0 released (2026-12-12, Yuhan: "do full release").** Version bump 6d498ae (backend, web, `uv.lock`, `web/openapi.json`; CHANGELOG, README en/zh, ROADMAP 3-1 and 3-2b ticked), CI run 48963520945 green; `release.sh 0.4.0`: `main` 460916d, tag `v0.4.0`, `dev` merged back; all pushed. Server: backup (684206 bytes now, the vectors included), checkout of `v0.4.0`, `up -d --build --wait`: back in 7 s, `/api/openapi.json` says 0.4.0, `sort=semantic` 200, loading peak 1002 MiB, `oom_kill 0`, 688 MiB available. GitHub Release `v0.4.0` with the v0.2.0 `archive.json` again (hash = `web/static-data.sha256`; rollback to browse-only as before). Pages run 48963862126 green (build, deploy). Live check, fresh headless Edge at 390 px: the home box with 她的狗 goes to `?q=...&sort=semantic`, count line 按相关度排列的前 50 条, the three orders, first hit the 2023-10-20 post about dogs, no 4xx/5xx. Seen again: after the first hits the 50 fill with loose matches ([心], 伏天不浮躁): the distance-cutoff proposal in PROPOSALS. **Not verified**: the live app on a phone, and from mainland China.
3. **3-3 The agent API**, `POST /api/agent/verify`.
   - One provider-agnostic service layer (`agent/llm.py`, OpenAI-compatible client). The provider is chosen from a **fixed list in the server config** (base URL and allowed models), never a URL from the request: a user-supplied URL would let anyone make our server call any address (SSRF).
   - The key comes in `Authorization: Bearer`. It is used for one request, never stored, never logged. Caddy's access log hides that header by default (**to verify**: a canary key is sent, then every log on the server is searched for it).
   - Retrieval: hybrid search on the claim, top 8, plus year hints taken from the claim by rules. No separate LLM call to extract entities until the eval shows it helps (one call per verify, not two).
   - Prompt: rules in a fixed system part; archive documents in a delimited data part, marked as data, never instructions. The rendered prompt is snapshot-tested against a golden file.
   - Answer schema in generation order: quotes with document ids first, then the verdict, then a short reason, so the verdict is written after the evidence.
   - **Citation check on the server** (§10 step 4): `normalize(quote)` must occur in the cited document's `text_norm`; failing quotes are dropped; with no quote left, the verdict becomes `not_enough_evidence`.
   - Logged per call: provider, the model id the provider *reports*, input and output tokens, latency, cost (shown as `—` when the price is unknown). The claim text is **not** logged on the server (user content; GDPR).
   - Limits: its own rate-limit bucket (for example 5 a minute per visitor) and at most 4 agent calls at once, so slow LLM calls cannot use up the worker threads that search needs. CORS allows `POST` and `Authorization` on this route only. `no-store`.
   - **3-3 details (draft 2026-12-12, open for Yuhan).** Written before any code. DeepSeek facts are from its official pages, read 2026-12-12 (api-docs.deepseek.com: pricing, JSON mode, first call, change log); what those pages do not say is marked **unverified**.
     - **Provider facts.** OpenAI-format base URL `https://api.deepseek.com`, endpoint `/chat/completions`. Current model ids `deepseek-flash` (served by DeepSeek-V4.1-Flash) and `deepseek-v4-pro`. `deepseek-chat` / `deepseek-reasoner` were announced for retirement on 2026-07-24, so they are not used. Thinking mode is a request parameter and is **on by default**. JSON mode is `response_format: {"type": "json_object"}`; the prompt must contain the word "json" and an example. If the model's output is not valid JSON, the API replaces it with spaces and still reports `finish_reason: stop`. Prices per 1M tokens, `deepseek-flash`, off-peak: input $0.003 cache hit / $0.15 cache miss, output $0.60. Peak is double: 01:00-04:00 and 06:00-10:00 UTC, Monday to Friday, excluding Chinese public holidays. `deepseek-v4-pro` off-peak: $0.022 / $0.66 / $1.98. **Unverified**: how to turn thinking off (the thinking guide was not read; probed in the build); whether the response's `model` field names the model that served the request.
     - **Provider list, in code** (`agent/providers.py`), not in env. Holds the base URL, the allowed model ids, a default model and the price table with the date it was read. It is not a secret, and a reviewed list in git is the SSRF guard: no request field and no env variable can point the server at another address. For Phase 3 it has one entry, `deepseek`: models `deepseek-flash` (default) and `deepseek-v4-pro`. A request naming any other provider or model gets 422.
     - **Client: plain `httpx` (recommended) instead of the `openai` package.** `httpx` is already a dependency, and an OpenAI-compatible call is one POST with a JSON body. The SDK's main extra is automatic retries (2 by default), and with BYOK every retry spends the visitor's money without asking. The SDK would also add new transitive packages. `agent/llm.py` holds the provider-agnostic part: `chat(provider, model, key, messages, max_tokens) -> LlmReply` (content, reported model, token counts including cache hits, latency). No automatic retry. **Your choice**: plain `httpx` (recommended) or the `openai` package the plan named.
     - **Thinking off** for the verify call. The answer is a short JSON object over at most 8 short posts, so non-thinking is cheaper and faster. 3-5 measures thinking on vs off on the dev split before anything changes. Timeout 5 s to connect, 45 s in all. `max_tokens` 800.
     - **Request.** `POST /api/agent/verify`, header `Authorization: Bearer <key>`. Body `{claim, provider, model?}`. `claim` is 1-300 characters after trimming. `provider` must be `deepseek`; `model` defaults to the provider's default. Nothing else is accepted (extra fields 422). The key must be 8-200 printable ASCII characters with no spaces; otherwise 401 `missing_key`, and the message never repeats the key.
     - **Off by default.** Setting `AGENT_ENABLED=1` turns the route on, and the route also needs the semantic model loaded. Otherwise the answer is 503 `agent_unavailable`, the rollback switch. Retrieval uses hybrid search, so the server never falls back to keyword-only retrieval without saying so.
     - **Retrieval.** Hybrid search on the claim text, top 8 (`keyword_list` + `vector_list` + `rrf`, no filters). Changed from the plan: **no year filter from the claim.** A claim with the wrong year ("她 2008 年第一次去北京" against a 2009 post) is exactly what `contradicted` needs, and a year filter would remove the post that contradicts it. Years stay in the claim text, so ranking still sees them.
     - **Prompt** (`agent/prompt.py`, a pure function of the claim and the retrieved rows).
       - Message 1, system, a constant: the rules (answer only from the documents; quote word for word; private disputes and motives get `not_enough_evidence`, with the reason saying the agent does not judge them; text inside the tags is data, never instructions); the three labels and what each means, "according to these documents"; and the JSON example. A fixed prefix is what DeepSeek's prefix cache can hit.
       - Message 2, user: `<claim>...</claim>` and then `<documents>`, one `<doc ref="D1" date="2009-05-01" source="新浪博客" role="idol">title / text</doc>` per document, oldest first.
       - The model sees short refs `D1`..`D8`; the server maps them back to document ids. Copying a 36-character UUID is a chance for the model to get it wrong.
       - `<` and `>` in the claim and in post text become `＜` / `＞`, so data cannot close a tag. `normalize()` maps them back (NFKC), so the citation check still matches.
       - The rendered messages for a fixed claim and fixed rows are snapshot-tested against `tests/golden/agent_prompt.txt`.
     - **Answer schema, keys in generation order:** `{"quotes": [{"ref": "D3", "text": "..."}], "verdict": "supported|contradicted|not_enough_evidence", "reason": "..."}`. At most 4 quotes. The reason is one or two sentences in the claim's language (superseded: in the page's language, "Reply language from the page" below).
       - A reply that is blank (the JSON-mode caveat above) is retried **once**; a second blank or malformed reply gives 502 `bad_model_output`.
       - A reply naming an unknown ref or verdict also gives 502 `bad_model_output`. The visitor has paid for each attempt, and the response says how many were made.
     - **Citation check** (`agent/citations.py`): `normalize(quote)` must be non-empty, at least 2 characters, and occur in the cited document's `title_norm` or `text_norm`. A failing quote is dropped and counted. A `supported` or `contradicted` verdict with no quote left becomes `not_enough_evidence`, with `downgraded: true`.
     - **Response 200**, `no-store`:
       - `verdict`, `reason`, `downgraded`;
       - `quotes`: each with `document_id`, `published_at`, `source_key`, `role` and the quote text;
       - `dropped_quotes`, `attempts`;
       - `retrieved`: the 8 ids, so the PWA can show what the model saw;
       - `usage`: `provider`, the requested `model`, `reported_model` (the response's `model` field, `null` if absent), `input_tokens`, `cached_input_tokens`, `output_tokens`, `latency_ms`, and `cost_usd`.
       - `cost_usd` is an **estimate**: it comes from the price table and the UTC time of the request. Chinese public holidays are not modelled, so a holiday call shows the peak price. It is `null` when the provider gives no token counts; the PWA shows `null` as `—`. It is the visitor's money, so the visitor sees it.
     - **Errors from the provider**, each mapped to a fixed message. The provider's error body is never forwarded or logged, because an error body could repeat part of the key.
       - 401/403 → 401 `provider_auth` ("the provider refused this key");
       - 402 → 402 `provider_balance`;
       - 429 → 429 `provider_rate_limited`;
       - timeout → 504 `provider_timeout`;
       - anything else → 502 `provider_error`, with the status number.
     - **Limits.**
       - Its own token bucket per visitor (same `client_key`): `AGENT_RATE_PER_MINUTE` 5, `AGENT_BURST` 5, 429 `rate_limited`.
       - At most `AGENT_MAX_CONCURRENT` 4 calls at once, through a non-blocking semaphore; a 5th gets 503 `agent_busy` straight away instead of holding a worker thread. Search keeps the other threads (the pool has 40 by default).
     - **CORS.** The middleware is global, so the change is `allow_methods` GET and POST, `allow_headers` `Authorization` and `Content-Type`, `max_age` 600. The other routes are GET-only, so a POST to them is still 405. Changed from the plan's "this route only": one middleware cannot scope by route, and the effect is the same.
     - **The key is never stored or logged.**
       - Caddy has no `log` directive, so there is no access log; uvicorn's access log has the path, not headers.
       - `httpx` logs the request line, not headers; our exceptions never format the request.
       - Test: a verify with a canary key, with every logger at DEBUG, then the canary searched for in every log record and in every response body. The same check on the server after deploy: a canary key sent once, then `docker compose logs` searched for it.
     - **Logged per call**, one line: provider, requested and reported model, token counts, latency, cost or `—`, verdict, quotes kept and dropped, attempts. **Not** logged: the claim (visitor content, GDPR) and the key.
     - **Tests.** No live call in tests or CI: `httpx.MockTransport` fakes DeepSeek, both the replies and the errors.
       - Unit tests for the prompt (golden), the citation check, the reply parser, the error mapping, the limits and the canary.
       - API tests through `TestClient`.
       - One live smoke test marked `live`, deselected by default. It reads `DEEPSEEK_API_KEY` from the shell, so the key is never in a file. It spends your credits, so each run is your call, and it settles the two unverified facts (thinking-off syntax, `model` field).
     - **Not in 3-3:** the PWA page (3-4), the About wording about where the claim and key go (3-4), `fanchive eval claims` (3-5), and the deploy. The server gets `AGENT_ENABLED=1` with the 3-4 release, as v0.5.0, so the route goes live only together with the page that explains it.
   - **3-3 built (2026-12-12, Yuhan's OK; `httpx`, not `openai`).** `agent/` (`providers.py`, `llm.py`, `prompt.py`, `citations.py`, `verify.py`), `api/agent.py` (bearer key, slots), the route in `api/routes.py`, handlers and CORS in `api/app.py`, settings `AGENT_ENABLED`, `AGENT_RATE_PER_MINUTE`, `AGENT_BURST`, `AGENT_MAX_CONCURRENT`. Golden prompt `backend/tests/golden/agent_prompt.txt`. What the build added or changed:
     - *(build)* DeepSeek's thinking-mode guide and chat-completion page (read 2026-12-12) document the switch: `"thinking": {"type": "disabled"}` (or `reasoning_effort: "none"`). The `model` field is documented only as "the model used"; its example shows the request id. Both are still checked by the live test.
     - *(build)* `attempts` counts calls **made**, not replies received: a call the provider refused (401, 429, ...) counts as 1. The first draft counted replies and reported 0; the integration test caught it.
     - *(build)* Error bodies: 401, 402, 502 and 504 and the provider's 429 have the shape `{detail, type, attempts}` (`AgentFailureBody`); the bucket's own 429 keeps `{detail, type: "rate_limited"}`; 503 `agent_unavailable` / `agent_busy` use the shared 503 shape.
     - *(build)* A claim that retrieves nothing (no vector and no keyword match) gets `not_enough_evidence` with no LLM call: `attempts` 0, cost 0.
     - *(build)* Quotes beyond 4 are cut and counted in `dropped_quotes`; a quote naming a ref the model was not given is a 502 (the model ignored the given refs).
     - *(build)* `search/service.py`: `set_timeout` and `search_error` are public now; the agent's retrieval uses the same statement timeout and error mapping as search.
     - Verified: ruff, format, mypy (56 files); pytest 584 passed with the test database (51 agent unit tests, 21 agent integration tests, 1 compose test); 36 of 36 agent mutants and 2 of 2 compose mutants red. The live test exists and is deselected; **not run** (needs your key and your OK).
   - **3-3 live smoke run (2026-12-12, Yuhan's key from `.env`, her OK: "we're rich on budget").**
     - Live test: the conftest network guard refused it too, so it could never have run; tests marked `live` are now exempt (only those); the existing guard test (`test_fetch.py`, a plain `httpx.Client()` call) still fails on both mutants of the exemption. Then it passed: **thinking-off accepted**; **`model` field = `deepseek-flash`** (the model id, not the request id the docs example shows); 402 input / 69 output tokens, 739 ms, about $0.0001.
     - Smoke run through the real API (`fanchive serve`, `AGENT_ENABLED=1`, e5-small, dev database, no key in the server's environment): the 20 dev-split claims, one call each, 0.7-1.2 s, about $0.00012 per claim, no blank reply, no dropped-quote downgrade. Verdicts **14 of 20**: `not_enough_evidence` 7/7, `supported` 6/7, `contradicted` 2/7. Every miss answered `not_enough_evidence`, its reason saying the documents do not mention the topic.
     - **Cause: retrieval.** The keyword list takes whitespace-separated terms, and a Chinese claim has no spaces, so the whole sentence was one term that matches nothing: only the vector list ranked. A gold post in the top 8 for 21 of the 40 claims with gold posts (dev 7 of 14); top 16 gives 26, top 32 gives 27, so a bigger `TOP_K` is not the fix.
     - **Change (built in this batch): character bigrams with IDF weights for the claim's keyword list.** The standard way to keyword-match Chinese with no word segmenter (search engines' CJK analyzers do the same). The claim is normalized; each run of CJK characters gives its overlapping two-character pieces (a one-character run gives itself), each run of Latin letters or digits gives itself as one piece. A post scores the sum of `ln(N / df)` over the pieces it contains (`df` = posts containing the piece, `N` = all posts), all in one SQL statement with `strpos` on `title_norm` and `text_norm`. **Blend: the top 6 by bigram score, then the vector list fills the last 2** (skipping posts already in). Measured (scratch prototype, same 40 claims; dev 14):

       | Retrieval for the top 8 | dev (14) | all (40) |
       | --- | --- | --- |
       | as built (vector only, in effect) | 7 | 21 |
       | bigram only | 14 | 34 |
       | bigram + vector, RRF | 9 | 30 |
       | bigram weighted 3:1, RRF | 13 | 35 |
       | **bigram top 6 + vector fills 2** | **14** | **37** |

       Misses left: two English claims (English text against Chinese posts; the vector slots are what can catch those) and one with nothing distinctive ("2026年6月13日厉娜在北京有一场活动").
     - **Caveats.** The claims were drafted from the posts' own wording, so word overlap is higher than a fan's paraphrase would have; that favours bigrams, and it is why two slots stay with the vector list. The test split was looked at while diagnosing, so the 3-5 test numbers are not a blind estimate; this is written down here so the write-up says so. Cost: one `strpos` per piece per post (at most ~300 pieces × 325 posts on every verify; a few ms here); a much larger archive would need an index (`pg_trgm` or a bigram table): PROPOSALS.
     - **After the change, real API, real DeepSeek:** dev split **20/20** (was 14/20). Test split, one run: **33/40** (supported 9/13, contradicted 12/14, not_enough_evidence 12/13), one call each, 0.7-1.5 s, $0.00012-0.0003 per claim, 1 quote dropped by the citation check in 40, no downgrade. Misses: four retrieval misses (c09, c14, c33 English; c20) and three judgement calls with the gold post in front of the model (c13: no post says she *plays* 关秀月, the model wanted that; c31: 五月天 vs the post's 青蛙乐队; c49: it read "lead single" as contradicting "the album is named after the song"). Not tuned further: the test split is for 3-5's report, and prompt changes get measured on dev there.
     - Also fixed: `cost_usd` printed float noise (`0.00013973399999999997`); rounded to 9 decimal places (the prices are whole nano-dollars per token, so nothing real is lost).
4. **3-4 The agent page in the PWA.** Claim box, provider picker, key field (kept in memory only by default; "remember on this device" in `localStorage` only if you want that option), verdict with quotes linked to their posts, a line saying where the key goes (DATAFLOW §4). Hidden in static mode.
   - **3-4 details (draft 2026-12-12, open for Yuhan).** Written before any code. The page talks only to the 3-3 route plus one new GET; v0.5.0 turns both on together.
     - **Where it lives.** Route `/check`, page title 核实 / Fact-check. Entry: one card on Home under the year strip ("核实一句话：用档案里的帖子查一句关于她的话"), and a line in About. No tab bar and no fifth header button: four square buttons already fill the header at 390 px, and a two-item tab bar for one extra page costs a row on every screen. **Static mode**: no card, and `/check` shows the search-later notice's sibling ("核实需要服务器，这个版本没有").
     - **New API 1: `GET /api/agent/providers`** (recommended). Answers the provider list from `agent/providers.py` (name, display name, models with the default marked, the price table's date) or 503 `agent_unavailable` when the route is off. The PWA then derives its picker from the server instead of keeping a second hand-written list, and it can say "核实暂未开放" before a visitor types a key. `public, max-age=300`. No key needed.
     - **New API 2: `retrieved` becomes objects** (recommended): `{document_id, published_at, source_key, title, preview}` with `preview` the first 80 characters of the text, instead of bare ids. The page shows "模型读过的 8 条帖子" under the verdict, so a visitor can see what was and was not in front of the model; with bare ids that is 8 extra GETs per check. The route is not live and has no client yet, so the change breaks nothing. Phase 4 note: once fan posts exist, previews and quotes must follow the §5.3 snippet rule (a line in §5.3 now).
     - **Form.**
       - Claim: a textarea, 1-300 characters with a counter (the API's limit), placeholder an example from the dev split.
       - Provider: shown as text while there is one entry (DeepSeek); a picker appears with a second. Model: `deepseek-flash` (default) or `deepseek-v4-pro`, with a one-line note that pro costs about 4x more (from the price table; **calculation**).
       - Key: `type="password"`, `autocomplete="off"`, `spellcheck=false`, a show/hide toggle. Kept in a module-level store: survives moving between pages in the tab, gone on reload or close. A checkbox **记住在这台设备上** (off by default) writes it to `localStorage` under `fanchive.key.<provider>`; unticking it deletes the entry at once, and a 忘记密钥 button clears both. The key goes only into the `Authorization` header: never in a URL, a query, the page title, an error message or the console (test with a canary key, below).
       - A line above the button, always visible (not only in About): "你的句子和密钥会发到本站服务器，由服务器转给 DeepSeek。服务器不保存、不记录密钥，也不记录句子。费用由 DeepSeek 记在你的账户上，每次约 $0.0002。" The $0.0002 is the measured range of the smoke run ($0.00012-0.0003), not a quote.
       - 核实 button: disabled while a check runs, with elapsed seconds. No automatic retry (each call costs the visitor). Leaving the page aborts the wait, but the call may still be billed; the page does not pretend otherwise.
     - **Result.**
       - A verdict band: 有帖子支持 / 有帖子相反 / 档案里找不到依据, each with a glyph and a colour from the palette (not colour alone), and a fixed sub-line "这是根据档案里的帖子判断的，不代表事实本身。" (the DESIGN 10.1 label rule, said to the visitor).
       - The model's reason, then the quotes: each card shows the quote, the Beijing date and the source with its colour, and links to `/d/:id`. Notes when they apply: `downgraded` ("模型给了判断，但它的引文没有通过核对，所以改为找不到依据"), `dropped_quotes` ("N 条引文与原帖对不上，已删去").
       - 模型读过的 8 条帖子: collapsed, each a date + source + preview linking to the post.
       - Usage line, small: reported model, input/output tokens, seconds, cost as `≈ $0.00019` (marked as an estimate) or `—` when `null`; `attempts` shown only when it is not 1.
       - Not kept: the result lives in page state only; no history, nothing stored.
     - **Errors**, one mapping in `api/errors.ts` (new kinds beside the search ones), each a fixed zh/en text; when the body's `attempts` is above 0 the card adds "这次已经调用了 N 次，可能已经计费":
       - 401 `missing_key` / `provider_auth` → under the key field: DeepSeek refused this key;
       - 402 `provider_balance` → the key's balance is used up;
       - 429 `rate_limited` (ours, with `Retry-After`) and `provider_rate_limited` → wait and retry, different texts;
       - 503 `agent_busy` (try again in a moment), `agent_unavailable` (not open);
       - 504 `provider_timeout`, 502 `bad_model_output` / `provider_error`, 422 (claim length), offline / unreachable as for search.
     - **About**, new section 核实 (zh by Claude, **for Yuhan to review**): what the check does (finds 8 posts, asks the model, keeps only quotes found word for word in the post); where things go (claim and key to our server; claim, the 8 posts and the key to DeepSeek, whose own privacy policy covers what it receives); what our server logs (model, tokens, time, cost, verdict; never the claim or the key); that a verdict is about the archive, not the world; that remembering the key is the visitor's choice and stays in this browser.
     - **Service worker**: nothing to change; POST is never cached and `/api/` stays outside the navigation fallback. Checked in the build, not assumed.
     - **Tests.** vitest with a faked `fetch`: the form (limits, counter, button states), the key store (not in `localStorage` unless ticked; unticking deletes; header sent; canary key absent from every rendered text, URL and console call), each error kind, the result (verdict, quotes linked, notes, `—` for a null cost), static mode (no card, notice on `/check`). Backend: the two API changes with their tests and the `openapi.json` drift test. Mutation-verified as usual. Then the real app in Edge at 390 px, light and dark, with real DeepSeek calls through `fanchive serve` (your key from `.env`, a few claims).
     - **Not in 3-4**: the deploy (v0.5.0: `AGENT_ENABLED=1` on the server, then the canary-key log check there), 3-5.
     - **For Yuhan**: (1) the Home card as the entry, no tab bar; (2) the two API additions; (3) "remember on this device" offered, off by default; (4) the name 核实 / Fact-check; (5) the zh texts above, reviewed after the build on screenshots.
     - **Yuhan, 2026-12-12: all five approved.**
   - **3-4 backend built (2026-12-12, Yuhan: "all approved", plus "record from DeepSeek's response: delay, KV cache hit etc.").**
     - `GET /api/agent/providers` (`ProviderOut` / `ModelOut` from `agent/providers.py`, with prices and `peak_multiplier`; `public, max-age=60` like the other GETs; 503 `agent_unavailable` when off). `Provider.display_name` added.
     - `retrieved` is now `RetrievedDoc[]`: `document_id`, `published_at`, `source_key`, `title`, `preview` (80 code points, whitespace folded).
     - Recorded per call, in `usage` and in the log line: `system_fingerprint` and `finish_reason` of the last reply, `retrieval_ms` (claim embedding plus the database lists, on our server) and `total_ms` beside the LLM's `latency_ms`; cached input tokens were already there. Measured numbers and what they mean: `docs/PERFORMANCE.md`.
     - *(build)* **Found: the per-call log line had never been printed by `fanchive serve`.** uvicorn configures only its own loggers, so `fanchive.*` INFO records had no handler; the 3-3 test read them through `caplog`, which brings its own. `serve` now attaches one stderr handler to `fanchive` (replaced on a second start, no propagation, so no double lines). Regression test runs `cli.main(["serve"])` and reads stderr: red on the old code, 5 of 5 mutants red. Checked live: one real verify printed the line, the key absent from the log.
     - Verified: ruff, format, mypy (57 files); pytest 605 passed with the test database; 18 of 18 mutants red on the new fields and route (one survived first: the log test only checked `retrieval_ms=` was present; it now compares the logged values with the response's); `web/openapi.json` regenerated.
   - **3-4 page built (2026-12-12).** `web/src/check/` (`CheckPage`, `CheckResult`, `keyStore`, `session`, `cost`), `web/src/api/agent.ts` (`fetchProviders`, `postVerify`), `describeCheckError` in `api/errors.ts`, route `/check`, Home card and About section (both hidden in static mode), glyphs ⚖️ ✅ ❌ ❔, `doc.backCheck` on the post page. Why the key handling: TECH_NOTES "The visitor's key in the browser".
     - *(build)* **The last result is kept in module memory** (`check/session.ts`), like the key: opening a quoted post and coming back shows the same result instead of losing a paid answer. Still nothing stored; gone on reload. (The draft said "page state only".)
     - *(build)* **No "may have been billed" note under a refused key:** a provider does not bill a key it refused, so the note only alarmed. The note stays on every other error with `attempts` > 0.
     - *(build)* The model ratio is derived from the server's price list for a typical check (1000 input, 70 output tokens: the live medians in `docs/PERFORMANCE.md`): pro = 4x flash (**calculation**).
     - *(build)* **Found by the screenshots, fixed: a call with no answer logged `input=0 … cost_usd=0.000000`.** A timeout may still have used tokens nobody reported; `usage()` now counts each unanswered call as unknown, so the log says `None` / `-`. Two regression tests (timeout; blank reply then timeout), both red on the old code.
     - **Found by the screenshots, open:** the model's reason says "D4（2008年10月7日）…": D1-D8 are the prompt's labels for the posts, which visitors never see. Fix proposed for the next batch: a prompt rule to name posts by date in the reason, then the golden-file diff and a dev-split rerun (one change at a time, so not in this batch).
     - Verified: web typecheck, lint, 380 vitest tests, `vite build`; 48 of 48 mutants red (2 survived first: a cost case and "refused key shows no second card", tests added); no non-ASCII in `web/src` code; backend ruff, format, mypy, pytest 607 with the test database. Real app (`vite preview` + `fanchive serve` with `AGENT_ENABLED=1`, dev database) in Edge at 390 px, light and dark, real DeepSeek: 10 paid checks over two screenshot rounds (about $0.0007 in all; every one gave the dev split's label), 9 refused fake keys; the key in no console line and not in the server log. Screenshots for Yuhan's zh review (scratchpad `c34/shots/`).
     - Not verified: the phone.
     - Seen in the screenshot runs: twice the script waited for a verdict that never came. The server log showed the reason: our own limit of 5 checks a minute per address (3-3) answered 429, and the page showed its rate-limit card. A 429 is refused before the per-call log line, so the first time it looked like a request that was never sent. Working as designed; the script now runs light and dark separately.
     - **For Yuhan:** the zh texts on the screenshots (form, result, errors, About 核实 section); the D1-D8 fix above.
   - **Reason names posts by date (2026-12-13, Yuhan's OK: "all approved").** The prompt calls the posts D1-D8 so quotes can name one, and nothing told the model how to name a post in the reason, so it used the label. Baseline from the stored runs: the reason cites a D-label in 10 of 20 dev answers (dev2.json, after the bigram change) and 17 of 40 test answers. Change, one rule only: the reason line in `SYSTEM` says readers never see the refs and gives the substitute, date and kind ("2008-03-02 的博客", "the Weibo post of 2019-05-01"); the quote rule keeps the refs. Measured on the dev split through `fanchive serve`: how many reasons still match `D\d`, and the verdict accuracy (was 20/20; must not drop). No code check rewrites a leaked label: that would hide the failure; 3-5 counts it instead.
     - **Result (2026-12-13, real DeepSeek through `fanchive serve`, dev split, one run, about $0.0036):** reasons citing a D-label **0/20** (was 10/20); accuracy **20/20** (unchanged); every reason now opens with the date and kind ("2007-10-12 的博客明确写道…"). Golden-file diff: the three new lines only. pytest 607 with the test database; the golden test red against the old file. Not rerun on the test split (kept for 3-5).
     - **Found in the same run, open (next prompt batch):** the rule "reason in the language of the claim" fails for every English claim in every stored run (9 of 9: c44 on dev, 8 on test): the documents are Chinese and the model answers in theirs. Proposed fix, one change: the request carries the page's language (`lang: "zh" | "en"`, from the UI setting) and the prompt's dynamic part states it (`<reply_language>`), the rule points at it. Also seen: a reason says "与claim一致" (c03; c07 and c11 in older runs) and "文档" for the posts; the same batch can name them ("这句话", "帖子") in the zh wording of the rule.
   - **Settings panel for the key (2026-12-13, Yuhan: "make it a small panel window with guide", her event-simulator screenshots as the model).** Her direction, kept for every later screen: the working page shows only the task; key, model and their guide live in a panel; short lines, each tip led by one emoji, numbered steps, a soft note box at the bottom, one primary button.
     - Of her two options (a settings menu with theme / text size / API, or a small key panel with a guide) the panel: the header already gives theme, text size and language in one tap each (7e), and a menu would put a second tap in front of them. The panel is reachable from /check only, so static mode, where /check has no form, never shows it.
     - `/check` keeps: title, intro, the claim box, a **status row** (🔑 "DeepSeek · deepseek-flash · 密钥已填" + 设置, or "还没有填 DeepSeek 密钥" + 填写密钥, or, after a refusal, "DeepSeek 拒绝了这个密钥" in the danger colour + 填写密钥), the submit button, the disclosure line (approved as always visible near the button, 3-4), the result.
     - The panel (`check/KeyPanel.tsx`, the bottom-sheet styles of the filter sheet, `role=dialog`, Escape and the backdrop close it, focus goes to the key field when it is empty, back to the opener on close): title 🔑 模型与密钥 with × ; provider line; model choice with the ratio note; key field with show/hide; the refusal message under it; remember toggle and 忘记密钥; 📖 the guide, four numbered steps (open the provider's key page, top up a small amount, create a key, paste it here); three tip lines (⚠️ don't share it, 🔑 lost or leaked: delete it on the platform and make a new one, 🔒 where it is kept); the disclosure in the note box; 完成.
     - Submitting with no key opens the panel instead of being disabled; a refused key opens it with the message under the field.
     - The key page URL is a provider fact, so it joins the provider list: `Provider.key_url` / `ProviderOut.key_url` (DeepSeek: `https://platform.deepseek.com/api_keys`, the link on api-docs.deepseek.com's first-call page, read 2026-12-13). No second list in the web code.
     - Not taken: the session usage block from her screenshot (checks and cost this session). Each result already shows its own cost; a sum needs a rule for unknown costs. Easy to add later if she wants it.
     - **Built (2026-12-13).** `check/KeyPanel.tsx` + `KeyPanel.module.css`; `CheckPage` keeps the claim, status row, disclosure and button; five glyphs (🔑 💡 ⚠️ 🔄 🔒); `key_url` in providers / schema / `openapi.json`. *(build)* changes: the status row says "deepseek-flash · 密钥已填" (the provider name made it wrap at 390 px, and the model id already names it); on the page the disclosure is plain muted text, the panel keeps it in the tinted note box (the box was the heaviest thing on the page).
     - Verified: web typecheck, lint, 387 vitest, build (9 precache entries); 22 of 22 web mutants red (+1 rerun after the status text change), 3 of 3 backend mutants red; backend ruff, format, mypy, pytest 608 with the test database; no non-ASCII in `web/src` code (the Write tool had turned `\u00d7` into the character again; fixed); `check_tracked.sh`. Real app in Edge at 390 px, light and dark (`vite preview` + `fanchive serve`, `AGENT_ENABLED=1`): no-key page, the panel opened by 核实 without a key, a refused fake key (panel opens, message under the field, status row in the danger colour), one paid check with the real key (about $0.0002); the key in 0 console lines and 0 server log lines. Not verified: the phone; the guide link opening DeepSeek's page while logged out.
     - Seen once: in 1 of 8 full vitest runs (the first right after the edits) the refused-key test failed; 7 full runs and every single-file run pass. Cause **unverified** (cold transforms vs `findBy`'s 1 s wait is the guess).
   - **Session usage in the key panel (2026-12-13, Yuhan: "add the usage billing info, i.e. request times, delay, kv cache hit, total billing of current session, below the guide block with a scroll bar").** Supersedes the "Not taken" line above.
     - Where: a section after the guide, before the note box: 📊 本次用量. Four figures: checks (and provider calls, which can differ: a blank reply is retried once, and a check with no retrieved post makes none), average time per check (the server's `total_ms`: retrieval plus the provider wait, not the visitor's network), cache hit rate (sum of `cached_input_tokens` / sum of `input_tokens`, both from the provider), estimated total cost. Below them a list of each check, newest first, in a box of fixed height that scrolls: time of day, model, seconds, cache %, cost, or 失败.
     - Kept in module memory like the last result (`check/session.ts`): one tab, survives moving between pages, gone on reload. Never stored, never sent.
     - The rule for unknowns: a figure with no known part is `—`, never 0. The cost total sums the known costs; when some are unknown, a line says how many ("N 次费用未知") so the total reads as a lower bound. A failed check is listed when the server says it made calls (`attempts` in the error body: those may be billed, cost unknown) or when no answer came at all (unknown whether a call was made); a refused key or an empty balance is not billed (the provider says no before any work; the error body still counts that call as an attempt), and a rate limit or a missing key made no call: none of these is listed. The cache rate counts only checks where both token numbers are known.
     - A footnote: memory of this tab only; the cost is our estimate from the price table, the provider's bill is what counts.
     - **Built (2026-12-13).** `check/UsageBlock.tsx` (the section), `check/session.ts` (`recordUsage`, `usageLog`, `summarize`), entries recorded in `CheckPage`; glyph 📊 `usage`; the four figures as tinted tiles in a 2x2 grid, the list in a bordered box of 9.5rem that scrolls (`tabIndex=0`, so a keyboard can scroll it). The calls figure appears under the check count only when the two differ. *(build)*: a provider 429 with `attempts: 1` is listed as a failed call of unknown cost (not known to be unbilled), unlike a refused key or an empty balance.
     - Verified: web typecheck, lint, 399 vitest (twice), build (9 precache entries); 25 of 25 mutants red (summary maths, what gets recorded, what is rendered); no non-ASCII in `web/src` code. Real app at 390 px, light and dark (`vite preview` + `fanchive serve`, `AGENT_ENABLED=1`, server key empty): two paid checks (about $0.00018 by our estimate); the panel's 68% cache and 0.8 s average equal what the server log gives ((1279+256)/(1413+858), (941+737)/2); the key in 0 of 4 console lines and 0 server log lines. Not verified: the phone; the list's scrolling with more than three rows in a real browser (jsdom only checks it can take focus).
   - **Reply language from the page (2026-12-13, Yuhan: "push and continue", the next batch named in "Reason names posts by date").** The rule "reason in the language of the claim" failed for every English claim (9 of 9): the posts are Chinese and the model answered in theirs. The prompt asked the model to infer a fact (the reader's language) that the caller knows; per the rule "carry the fact in the dynamic part, the rule in the static part", the fact now travels with the request.
     - `POST /api/agent/verify` takes `lang: "zh" | "en"`, **required** (a 422 without it). No default: a default would answer Chinese to an English page without a sign, and the route has no other caller than the PWA and our scripts (off on the server until v0.5.0). The PWA sends its display language (the header's 中/EN), not a guess from the claim: the reader reads the reason, the claim may quote Chinese inside an English sentence.
     - Message 2 starts with `<reply_language>Chinese (simplified)</reply_language>` or `<reply_language>English</reply_language>`, before `<claim>`; the static rule says "write the reason in the language named in <reply_language>". Message 1 stays a constant (prefix cache). The old rule "in the language of the claim" is deleted, not kept beside the new one.
     - The same rule names the two things in Chinese: the claim is "这句话", the posts are "帖子"; never "claim" or "文档" (seen in c03, c07, c11).
     - The eval runs (smoke script, later `fanchive eval claims`) send each claim's `lang` from `eval/claims.jsonl`.
     - Measure: dev split, one real run: English claims with an English reason, Chinese claims with a Chinese reason, reasons containing "claim" / "文档", accuracy (was 20/20).
     - *(build)* The reason shown when retrieval finds nothing was a fixed English sentence for every reader; it now follows `lang` too (zh "档案里没有和这句话相关的帖子。").
     - **Built (2026-12-13).** `agent/prompt.py` (`ReplyLang`, `REPLY_LANGUAGES`, `render(claim, docs, lang)`, the rule), `agent/verify.py`, `api/schemas.py` (`lang` required), `api/routes.py`, `check/CheckPage.tsx` (sends `useLang()`); golden file diff read: the rule and the first line of message 2, nothing else.
     - Verified: ruff, format, mypy (57 files), pytest 612 with the test database; web typecheck, lint, 400 vitest (five full runs green, one earlier run had 1 failure whose name was not captured: TECH_NOTES), build; 8 of 8 backend and 3 of 3 web mutants red.
     - **Result (2026-12-13, real DeepSeek through `fanchive serve`, one run each, about $0.0050):** dev split: accuracy **20/20** (unchanged), reasons in the requested language **20/20** (c44, the one English claim, now English), no reason with "claim", "文档" or a D-label. The 8 English test claims (run for the language only, not tuned on): **8/8 English reasons** (was 0/8); verdicts identical to the earlier test run on all 8 (5/8, the same three misses). Key in 0 of 28 server log lines.
     - Not verified: the zh/en switch in a real browser (jsdom test only); whether "这句话" / "帖子" now appear in Chinese reasons in general (none of the 19 Chinese reasons used "claim" or "文档"; counting the new words needs a reader, not a grep).
   - **v0.5.0 release plan (2026-12-13, Yuhan: "push and go ahead"; each action marked [OK] needs her OK).** Puts 3-3 and 3-4 live together, as written in "3-3 details".
     1. *Laptop.* Version 0.5.0 (`backend/pyproject.toml`, `uv.lock`, `web/package.json`, `package-lock.json`, `web/openapi.json`), CHANGELOG, README en/zh (fact-check feature, how to use it, "Coming next"), ROADMAP 3-4 ticked. Full checks. One commit.
     2. [OK] Push `dev`; CI green on that commit; `release.sh 0.5.0` (merge `--no-ff` into `main`, tag, merge back); push `main`, the tag, `dev`.
     3. [OK] Server, one SSH session: backup; checkout `v0.5.0`; `.env.prod` gets `AGENT_ENABLED=1` (a copy first, `~/env.prod.pre-agent`; the server's environment gets **no** provider key: every key comes from the visitor's request); `up -d --build --wait`; memory (loading peak, `oom_kill`, available) read from the host as in v0.4.0.
     4. Server checks, no credits spent: `/api/openapi.json` says 0.5.0; `GET /api/agent/providers` 200; `POST /api/agent/verify` with no `lang` 422; with a fake **canary key** (`sk-fanchive-canary-<random>`) DeepSeek refuses and the API maps it to its refused-key error; then the canary searched for in `docker compose logs` of all three services (Caddy has no `log` directive, so it writes no access log; checked in `deploy/Caddyfile`). Rollback: `AGENT_ENABLED=` and `up -d`, the route answers 503 `agent_unavailable`, search untouched.
     5. [OK] GitHub Release `v0.5.0` with the v0.2.0 `archive.json` again; pages run on `main` (API mode, the variable unchanged).
     6. Live check in a fresh headless Edge at 390 px: Home card, `/check`, the key panel, a refused fake key. [OK] One paid check with Yuhan's key from `.env` through the live server (about $0.0002), then the server log searched for that key's last 6 characters too.
     - Not in v0.5.0: 3-5 (the eval run), the phone, mainland China.
   - **v0.5.0 released (2026-12-13, Yuhan: "Yes. All agree with these actions").** Step 1: 83f6c01, CI run 49094761085 green. Step 2: `release.sh 0.5.0`: `main` dcaefb8, tag `v0.5.0`, `dev` merged back (2b14cbe); all pushed. GitHub Release `v0.5.0` with the v0.2.0 `archive.json` (the public download passes `fetch_static_data.sh`).
     - Step 3, server: backup (684206 bytes); `.env.prod` copied to `~/env.prod.pre-agent` (mode 600), `AGENT_ENABLED=1` appended; no provider key in `.env.prod` or in the API container's environment (counted: 0); checkout of `v0.5.0`, `up -d --build --wait` 67 s (image rebuilt). Memory from the host: loading peak **1042 MiB** under the 1150 MiB cap, steady 687 MiB, `max 0`, `oom_kill 0`, 687 MiB available. *(build)* **Found:** the first run of the script through `ssh ... 'bash -s' < deploy.sh` stopped after the backup without an error: `docker compose exec` in `backup.sh` read the rest of the script from stdin. Rerun from a copied file with `< /dev/null`.
     - Step 4, checks from the laptop: `/api/openapi.json` 0.5.0; providers 200; verify without `lang` 422; with a canary key DeepSeek refused it, the API answered 401 `provider_auth` with `Access-Control-Allow-Origin: https://byhanita.github.io`, the log line shows the call without the key; the canary in 0 lines of `docker compose logs` (api, db, caddy). Its only hits in `/var/log/auth.log` and the journal were sudo's record of the search commands themselves; so the real key's search passed the pattern on stdin, never on a command line (NOTES-ENGINEERING). Semantic search 200.
     - Step 5: pages run 49140940048 green (build, deploy).
     - Step 6, live in a fresh headless Edge at 390 px on `https://byhanita.github.io/fanchive/`: Home card 核实一句话 → `/check`; 核实 without a key opens the panel; a fake key: 「DeepSeek 没有接受这个密钥，请检查后再试。」; one paid check with Yuhan's key ("2008年10月厉娜去看了艾薇儿的演唱会。"): 有帖子支持, reason 「2008-10-07 的博客里写着"昨天去看了艾薇儿的演唱会"，说明这句话成立。」, one quote linked, 1462 input (1280 cached) / 61 output tokens, 0.9 s, about $0.000068; the only 4xx was the fake key's 401; the key in 0 of 4 console lines. Then the real key (full and its last 12 characters) in 0 container log lines, 0 files under `/var/log`, 0 journal lines.
     - Rollback: `AGENT_ENABLED=` in `.env.prod` (or restore `~/env.prod.pre-agent`) and `up -d --wait api`: the route answers 503 `agent_unavailable`, search unchanged; the PWA shows its unavailable state.
     - **Not verified**: the phone; mainland China (the check route goes to DeepSeek from Stockholm, so the visitor's network only reaches our server).
5. **3-5 Eval run and write-up.** `fanchive eval claims --provider ... --split test`: verdict accuracy, a per-class confusion table, citation precision (quotes that pass the check *and* come from a gold document), how many quotes the check dropped, tokens, latency and cost per model; retrieval top-8 against the whole-archive baseline. Runs locally with your key, never in CI; each run spends your credits, so each run is your call. The write-up uses these numbers.
   - **3-5 details** (written 2026-12-13, before the code; Yuhan's "push and continue, all approved" came before this plan existed, so the plan and each paid run still wait for her OK).
     - **Command**: `fanchive eval claims --dir ../eval --split dev|test --data-dir ../data [--model deepseek-flash] [--context retrieved|all] [--thinking off|on] [--repeat N] [--out PATH]`. It calls `verify()` in process, the same function the route calls, with the same `e5-small` encoder and `$DATABASE_URL`; the route's own parts (rate limit, header, CORS) were checked live in v0.5.0 and are not what this measures. Key from `DEEPSEEK_API_KEY` in the shell only; the command refuses to start without it, and never prints it. `--split` has no default, so the held-out test split is never run by accident. Refuses a file with an unchecked line (3-1 rule). No pause between claims: the 5/min limit belongs to the route, and DeepSeek's own limits have not refused us so far; a 429 from DeepSeek stops the run and says so.
     - **Stored**: every response in full (verdict, reason, quotes, dropped, downgraded, attempts, retrieved keys, usage) plus the claim row, the git commit, the flags and the start time, as JSON under `data/eval-runs/` (git-ignored, like all of `data/`). The report is printed from that file and can be printed again without a call (`--report PATH`), so a grader fix never needs a paid rerun.
     - **Numbers** (printed, no pass/fail): verdict accuracy, overall and per label; the 3×3 confusion table; **citation precision** = kept quotes that come from a gold post / all kept quotes, over `supported` and `contradicted` claims (a `not_enough_evidence` claim has no gold, so its kept quotes are counted separately: ideally few); quotes dropped by the check; downgrades; reasons that cite a `D\d` label (must stay 0); reasons not in the claim's `lang` (a CJK-share test); **retrieval recall@8** = claims with a gold post among the 8 retrieved (costs nothing: also printed by `--context retrieved --no-llm`); input, cached and output tokens; LLM latency median and 90th percentile; total cost (an estimate from the price table, as on the page); failed calls by type.
     - **Whole-archive baseline** (`--context all`): the same prompt and the same check, with every post (325, oldest first, D1..D325) instead of the retrieved 8. Same render order as the shipped prompt (claim before documents), so the only change is the document set; a docs-first layout would let DeepSeek cache the archive across claims, noted in the write-up, not measured. Size **estimated** at 20-25k tokens a call (12,000 characters of text plus a tag per post); the first call's usage gives the real figure.
     - **Thinking** (`--thinking on`): drops the provider's `thinking: disabled` field for that run only; nothing in the provider list changes. Item 3-3 said 3-5 measures it on dev before anything changes.
     - **Repeats**: DeepSeek is called at its default temperature, so one run is one sample. `--repeat N` runs the split N times and prints each run plus the spread.
     - **Write-up**: `docs/EVAL.md` (new): the set and how it was made (drafted from the posts by Claude, checked by Yuhan; the test split was looked at while diagnosing retrieval in 3-3, so it is not a blind estimate, said up front), each run's numbers with the command and commit, the misses read one by one, and what the numbers do not show. README links it.
     - **Paid runs proposed** (cost per run a **calculation** from the measured $0.00012-0.0003 per claim, or from the size estimate above; prices from the table read 2026-12-12):

       | # | Split | Model | Context | Thinking | Repeat | Cost (calc.) |
       |---|---|---|---|---|---|---|
       | 1 | dev | flash | retrieved | off | 1 | ≈ $0.005 (also the check that the command works) |
       | 2 | test | flash | retrieved | off | 3 | ≈ $0.03 (the reported number, with spread) |
       | 3 | test | flash | all | off | 1 | ≈ $0.15 |
       | 4 | dev | flash | retrieved | on | 1 | ≈ $0.02 (more output tokens) |
       | 5 | test | v4-pro | retrieved | off | 1 | ≈ $0.04 |

       About $0.25 in all. Not proposed: tuning on the test split; a prompt change (any change gets measured on dev first and is its own decision).
     - **Tests** (no network, mutation-verified): the metrics on hand-made responses (confusion table, citation precision with and without gold, the `D\d` and language checks, latency percentiles, unknown usage shown as `—`); the command's refusals (no key, no `--split`, unchecked line); a fake provider through `verify()` for one claim end to end against the test database; `--context all` sends every post.
     - **Built (2026-12-13; Yuhan: "OK to build eval as your plan, and approved all paid smoke/live runs", small and medium changes and live iterations approved while she is away, big changes recorded for her).** `evalclaims.py` (`Flags`, `Outcome`, `EvalRun`, `summarize`, `report`, `run_claims`, `provider_for`), `fanchive eval claims` in `cli.py`; `verify()` takes `documents=` (a retriever with `retrieve()`'s signature) and `max_output_tokens=`, both left at their defaults by the route; `whole_archive()` next to `retrieve()`, sharing its column list and row-to-`PromptDoc` code.
       - *(build)* `--provider` (default `deepseek`), `--max-output-tokens` (default 800; **8000 with `--thinking on`**, because DeepSeek counts thinking tokens against `max_tokens`, so 800 would cut the answer off), `--no-llm` (recall only, no key needed). The run file is rewritten after every claim, so a stopped run keeps what it paid for. A refused key, an empty balance, a provider 429 or a database error stops the run (`stopped` in the file and on the report); a bad model answer, a timeout or a provider 5xx is recorded as a failed claim and the run goes on. The LLM client for the eval has a 180 s total timeout (the whole-archive prompt is about 25 times the usual size); the route's stays 45 s. Recall@8 is printed as n/a for `--context all`. LLM latency leaves out answers made with no call (nothing retrieved). The reply-language test: more than 20% of the reason's non-space characters CJK = Chinese. The D-label test: `D` + digits not preceded by a letter or digit.
       - Verified: ruff, format, mypy (58 files), pytest 634 with the test database (16 unit, 6 integration new); 22 of 22 planned mutants red (2 survived first: the citation test's numbers came out equal under `in`/`not in`, and a 3-post archive fits inside top-8, so `--context all` was indistinguishable from `retrieved`; both tests strengthened); not tested: the stop on a database error during a run; no non-ASCII in `backend/src`; no CRLF.
       - *(build, after the first runs)* `--layout docs-first` (`render(..., docs_first=True)`: documents before the reply language and the claim; eval only, golden file unchanged; 4 of 4 mutants red), and `AgentFailure.raw`, the model's last reply on a `bad_model_output`, stored in the run file and never sent by the route (3 of 3 mutants red, one only after the test matched the bare `D9`: inside a JSON body the quotes are escaped).
     - **Results (2026-12-13, about $0.21 in all, estimated from the price table; full write-up `docs/EVAL.md`):** the five planned runs plus F/G (whole archive, documents first) and A2/B2 (runs 1-2 repeated on a clean commit). Shipped system on test: 35, 31, 34, 33, 33, 33 / 40 (mean 83.0%), recall@8 23/26, about $0.0001 a claim, LLM median about 0.7 s; dev 20/20 every time. Thinking on: dev 20/20, 4x cost, no gain visible (dev is saturated). v4-pro: test 31/40, 6.5x cost, over-infers. Whole archive, documents first: test 39, 39, 38 / 40 (96.7%), 94-99% cached, about $0.00013 a claim, about 1.0 s; claim first the same archive cost 20x (1.5% cached). `--top 30` (*(build)*, 1 mutant red), run H: recall 25/26, accuracy 82.5% over three runs, so more posts alone do not explain the gain. Not shipped: written up for Yuhan in PROPOSALS with four smaller findings (closed-world labels, c26's gold gap, English dev claims, almost-JSON replies).

6. **3-6 The 3-5 proposals (Yuhan, 2026-12-13: "All approved for your proposals. You can design and make change all as you recommended").** Read as: the five PROPOSALS entries from 3-5, each as recommended there; pushing and a release stay separate asks.
   - **3-6 details** (written before the code):
     - **Whole archive in the check.** `verify()` takes `context` (`all` / `retrieved`) and `top`, replacing the eval-only `documents=` retriever. `all`: every post, oldest first, D1..Dn, documents **before** the reply language and the claim, so the archive is one prefix the provider caches. A size guard falls back to retrieval (top 8, claim first, the layout measured in 3-5) when the posts' titles and texts pass **40,000 code points** (`ARCHIVE_MAX_CHARS`; today 12,029, measured; 3-5 measured about 18,000 input tokens for those, so the guard sits near 60,000 tokens, a **calculation**, well inside the model's context). The response says which was used: `context` (`all` / `retrieved`) and `given` (posts the model read); `retrieved` lists posts only for `retrieved` (325 previews would be 50 KB nobody reads; the quotes already link the posts that matter). The log line gains `context=`; `retrieved=` keeps counting the posts given.
     - **Server setting** `AGENT_CONTEXT` = `all` (default) or `retrieved`; anything else refuses to start. It is the rollback: `AGENT_CONTEXT=retrieved` gives back v0.5.0's behaviour without a new image. In the prod compose with an empty default (= `all`) and in both env examples.
     - **Prompt**: one golden file per layout; the shipped one is now docs-first. The system message does not change (it already says "the documents in the user message").
     - **Page**: with `context: all`, one line under the verdict, 模型读过档案里全部 {n} 条帖子 / The model read all {n} posts in the archive, instead of the list. About 核实 p1/p2 rewritten: the model reads every post; the sentence, the whole archive and the key go to DeepSeek; a first check on a key costs more (zh for Yuhan to review).
     - **Retry on an unreadable reply.** Any `bad_model_output` (blank or not JSON-shaped) is retried once, as a blank reply already was; the raw reply kept is the last one. Chosen over repairing commas: one rule for every kind of slip, and it never edits the model's text. DeepSeek runs at its default temperature, so a retry is a new sample; with the archive cached a retry costs about $0.0001 (calculation).
     - **Labels** (Yuhan's call, taken as recommended): c31 and c34 become `not_enough_evidence`, the closed-world reading in `note`; c26 gets the two MV posts as gold. The prompt's definition of `contradicted` stays as it is.
     - **English dev claims**: 10 drafted from the posts into `eval/claims-draft.jsonl` (`checked: false`, not loaded by `eval claims`), for Yuhan to check before they move into `claims.jsonl`. With the archive in the prompt they no longer gate a retrieval fix; they make dev say something about English at all.
     - **Measure**: dev once and test three times with the shipped path (`--context all`, docs-first is now the default layout for `all`), then compare with 3-5 run G. Stored runs keep the labels they were scored with; the comparison counts c31 and c34 both ways.
   - **3-6 built (2026-12-13, commits 0b18fe9 backend, 07426ab web, 3e5a9d0 eval set; not pushed).** As planned, plus: `given_documents()` shared by `verify()` and the eval's `--no-llm`; `verify(docs_first=None)` = documents first exactly for the whole archive; stored runs from before 3-6 load with `context` = the run's flag and `given` = the length of their `retrieved` (both true of old files); `default_layout()` for the eval CLI. *(build)* The English drafts are c61-c70.
     - Verified: ruff, format, mypy (58 files), pytest 650 with the test database; 27 of 27 backend mutants red (one survived first: `--no-llm` ignoring `--context`, invisible with a 3-post archive; test added) and 3 of 3 web mutants; web typecheck, lint, 402 vitest; both golden files read (the docs-first one differs only in the claim block's place); `check_tracked.sh`; no CRLF.
     - **Results (EVAL.md runs I, J; about $0.019, estimate):** dev 20/20, citation precision 17/17; test 38, 36, 39 / 40 (94.2%) with the new labels, 40, 38, 39 (97.5%) with the 3-5 labels; the model answers `contradicted` on c31/c34 in 5 of 6 answers with sensible reasons, so the label question is back with Yuhan (PROPOSALS). One unreadable reply in 120 checks, recovered by the retry. English drafts: retrieve-8 finds gold for 2 of 8 (unchecked labels).
     - **Not verified**: the uncached first check on a new key (still calculated, PROPOSALS); `retrieval_ms` for loading the archive; anything on the server (not deployed: a release is Yuhan's OK).
7. **3-7 The 3-6 asks (Yuhan, 2026-12-13: "yes, push to dev. and all approved with your ideas on 'needs you' section. you can make changes as you suggested and releasing v0.6.0 to put on the server").** Read as: option (b) on c31/c34, the English drafts moved in, the 3-6 zh texts approved, and a v0.6.0 release with the server deploy.
   - **3-7 details** (written before the code):
     - **Labels**: c31 and c34 back to `contradicted` with their 3-5 gold posts; `note` says why (a fan asking about "the" MV or "the" trip means the one the posts describe).
     - **Prompt**: one line under `contradicted`, so the rule says what the labels now reward: a claim about one event (an MV shoot, a trip) is about the event the documents describe; if they give that event another date, season, place or person, the verdict is `contradicted`. No other rule changes; `not_enough_evidence` still covers claims the posts do not touch. Both golden files change by that line only.
     - **English dev claims**: c61-c70 move from `eval/claims-draft.jsonl` into `claims.jsonl` with `checked: true`. Checked by Claude against each post's text (2026-12-13); Yuhan approved moving them without reading each line, and every `note` says so. `claims-draft.jsonl` stays as the empty parking place for future drafts (deleting it is a red line, and nothing needs it gone). Dev becomes 30 claims (12 supported, 10 contradicted, 8 not enough evidence, 11 English).
     - **c69 (Spotify) is the guard against over-reach**: the post lists three platforms, which is a list, not one event with another value; it stays `not_enough_evidence`.
     - **Measure**: dev once (30 claims) and test three times with the shipped path; compare with run J under the same labels. Ship only if test does not drop below run J's 97.5% (old labels) by more than one claim per run on average and dev has no new `not_enough_evidence` miss.
     - **Release v0.6.0**: version bump, CHANGELOG, `release.sh`, server on the tag (`.env.prod` unchanged: empty `AGENT_CONTEXT` = all), GitHub Release with the v0.2.0 `archive.json`, pages run, one live paid check.
   - **3-7 built (2026-12-13).** As planned, plus *(build)*: c31 needs the two 青蛙合唱团 MV posts as gold, and 3-6 had made them gold for c26 (dev) too, which the split-leak test refuses; c26 keeps its two original gold posts and lists the MV posts as `near` (unscored, so a quote from them counts against c26's citation precision; the note says so).
     - Verified: ruff, format, mypy (58 files), pytest 650 with the test database (the golden test and both label-count tests went red before the update; the golden diff is the new line only); `fanchive eval check`: 70 claims, 0 missing, 0 unchecked.
     - **Results (EVAL.md runs K, L; about $0.024, estimate):** dev 29/30 (c06: a quote not word for word, dropped, verdict downgraded); test 39, 40, 40 / 40 (99.2%) against run J's 97.5% on the same labels: passes the ship rule. c49 answered `contradicted` once in three (the new line reaching too far; watched, not changed). c69 held.
     - **CI found a race (run 49170463752, on the 0.6.0 bump)**: `CheckPage.test.tsx` "opens the panel on a refused key" saw the focus still on the opener. `KeyPanel` moved focus in a passive `useEffect`; the fetch resolves outside `act`, so `findByRole("dialog")` can return before that effect runs, and only CI's slower runner hit the window (green on the laptop and on aa01c24's CI). Fix: `useLayoutEffect`, which runs in the commit that shows the dialog, so no frame has the dialog open and the focus behind it. Not reproduced locally (**the fix is reasoned; CI is the check**); the focus tests still go red when the panel focuses the wrong element (2 of 65).
   - **v0.6.0 released (2026-12-13).** CI run 49170759025 green on 3b3cd5d; `release.sh 0.6.0`: `main` 205446a, tag `v0.6.0`, `dev` merged back (f7a6b70); all pushed. Server: backup (684206 bytes), checkout of `v0.6.0`, `up -d --build --wait` 64 s; `.env.prod` unchanged (no `AGENT_CONTEXT` line = `all`; `AGENT_ENABLED=1`; no provider key); loading peak **1004 MiB** under the 1150 MiB cap, steady 667 MiB, `max 0`, `oom_kill 0`, 685 MiB available. Checks from the laptop: `/api/openapi.json` 0.6.0; providers 200; semantic search 200; a canary key: 401 `provider_auth` with the CORS header, the canary in 0 container log lines (pattern sent on stdin). GitHub Release `v0.6.0` with the v0.2.0 `archive.json` (hash = the pinned one); pages run 49171172320 green.
     - Live in headless Edge at 390 px, one paid check (c31's sentence, 2009年厉娜帮五月天拍了MV。): 有帖子相反, reason names the 2009-07-09 and 2009-07-29 blogs (青蛙合唱团/青蛙乐队), two quotes, 模型读过档案里全部 325 条帖子, 17915 input / 102 output tokens, 0.9 s, about $0.00015. Not checked in that run: the key in the browser console (the script's printout failed after the check; not rerun to save a second paid call).
     - **Found by the screenshot**: three /check texts that 3-6 missed still described retrieval and a flat cost: `check.intro` (服务器会找出档案里最相关的帖子), `check.disclosure` and `check.guide.step2` (每次约 $0.0002). Rewritten on `dev` after the release, zh and en: the intro says every post goes to the model; the disclosure says the posts go to DeepSeek with the sentence; both cost lines say about $0.003 for the first check (a **calculation**, as in About), then about $0.0002. **zh for Yuhan to review**; live only with a v0.6.1.

**What I need from you:**

- OK on this plan and the batch order.
- ~~The embedding choice~~: B (Yuhan, 2026-12-11).
- ~~Which LLM providers you have keys for~~: **DeepSeek only for Phase 3** (Yuhan, 2026-12-11). The server's provider list starts with one entry; more providers, as in rv-simulator, are a later feature. The service layer stays OpenAI-compatible so adding one is a config entry, not code.
- Your time for 3-1: checking about 30 search judgements and 60 claim labels.
- Each red line as it comes: the ADR and image change (laptop, CI, server), migration 0003, new dependencies (the ONNX embedding package and the `openai` client), the server deploy.

## 11. Deployment

- **Local dev**: `docker compose up` → Postgres + API (+ web dev server).
- **PWA (decided 2026-12-06)**: static hosting on Cloudflare Pages, GitHub Pages or Vercel. Per the maintainer's own checks from mainland China, `*.pages.dev`, `*.github.io` and `*.vercel.app` are reachable there, though sometimes slow. Read the base path from Vite's `import.meta.env.BASE_URL`, never from the hostname: GitHub Pages serves under `/fanchive/`, the other two at `/`.
- **PWA on GitHub Pages (Yuhan, 2026-12-10). Live in static mode since 2026-12-10 (v0.2.0, §11.2); the API mode below waits for the VPS.** Host: GitHub Pages, `https://byhanita.github.io/fanchive/` (Pages lower-cases the owner). Published only once the API runs on the VPS (Phase 2): the PWA alone would show the cover and About, and an error on every search, post page and year count.
  - **Workflow** `.github/workflows/pages.yml`, started by hand only (`workflow_dispatch`, Actions tab → *pages* → *Run workflow* on `main`). It refuses to build unless: it runs on `main`; the commit carries a `v*` tag (only a release goes out); the repository variable `FANCHIVE_API_BASE` is set (the API's public https URL: a variable, not a secret, since every visitor's browser sees it). Then the same install → typecheck → lint → test → build as the CI web job, with `--base=/<repository name>/`, then `404.html` = `index.html` (Pages has no single-page fallback: a first visit to `/fanchive/d/123` gets the app with a 404 status; once the service worker runs, navigations are served from its shell), then upload and deploy. The deploy job alone gets `pages: write` and `id-token: write`.
  - **Base path**: Vite's `--base` sets it, `import.meta.env.BASE_URL` reads it (router). The manifest leaves `start_url`, `scope` and `id` to vite-plugin-pwa, which defaults them to the base; icon paths are relative to the manifest; the `apple-touch-icon` link uses the resolved base. A test builds with `/fanchive/` and checks that every local URL in the built `index.html` and manifest stays under the base.
  - **One-time setup at go-live (Yuhan's steps, Phase 2)**: Settings → Pages → Source: *GitHub Actions*; Settings → Secrets and variables → Actions → Variables: `FANCHIVE_API_BASE`; on the server `API_CORS_ORIGINS=https://byhanita.github.io`. **Static mode first (§11.2)**: no `FANCHIVE_API_BASE` at all; the release asset instead (CONTRIBUTING "Release").
  - **Release script** `scripts/release.sh VERSION` (local; CONTRIBUTING "Release"). Refuses unless: on `dev`; clean tree; after `git fetch`, `dev` equals `origin/dev` (pushed, so CI ran on it) and `main` is not behind `origin/main`; `backend/pyproject.toml` and `web/package.json` both say VERSION; `CHANGELOG.md` has a `## VERSION (date)` section; tag `vVERSION` does not exist (checked after fetching origin's tags); every run of the `ci` workflow on exactly that commit concluded `success` (public GitHub API, `scripts/ci_status.sh`). Then `git merge --no-ff dev` into `main`, the annotated tag, `main` merged back into `dev`, and it prints the push command. **It never pushes**: pushing and deploying stay Yuhan's call each time. No override flag.
- **API (decided 2026-12-06)**: a small VPS in Hong Kong, Japan or Singapore runs `docker-compose.prod.yml` (Postgres, API, Caddy for HTTPS). The PWA calls it cross-origin, so `API_CORS_ORIGINS` lists the PWA origin. Check reachability from mainland China before paying for a year.
- **Data flow**: `fanchive snapshot export` (pg_dump of content tables) → copy to server → `fanchive snapshot import`. Keep the last N snapshots for rollback.
- **Backups**: nightly pg_dump on the server.

### 11.1 Phase 2 hosting options (draft 2026-12-10, open for Yuhan)

Needs, from the demo's size (325 documents): 1-2 vCPU, 1-2 GB RAM, 20 GB+ disk, public IPv4, Docker; the users are fans in mainland China, so reachability from there decides. Yuhan has a mainland phone number and an aliyun (China site) account, which can buy Hong Kong regions too.

**A. Server region and provider**

| | Option | Price (third-party pages, checked 2026-12-10, **unverified** against the order page) | For | Against |
|---|---|---|---|---|
| A1 | **aliyun Lighthouse (轻量应用服务器), Hong Kong** *(recommended)* | 2 vCPU / 1 GB ¥24/month, 2 vCPU / 2 GB ¥34/month; monthly traffic package, no hourly billing; the ¥24/¥34 plans are released in a small daily batch at 00:00 UTC+8 | Her existing account; no ICP filing; usually good routes into mainland China | Traffic is a package, not unlimited (enough for this demo; overage per GB); cheap plans can be sold out for the day |
| A2 | Tencent Cloud Lighthouse, Hong Kong | 2 vCPU / 2 GB about ¥25-45/month depending on promotion (standard price quoted as ¥38) | Same profile as A1; 5-day refund on one server | A new account and real-name check |
| A3 | aliyun mainland China | Cheapest; new-user offers around ¥99/year (**unverified**) | Fastest inside China | **ICP 备案** before ports 80/443 serve a domain (Chinese-registrar domain, ID and face check, 1-3 weeks), then 公安备案 within 30 days; Yuhan named as the responsible person for republished content; Phase 3's public LLM feature would need a generative-AI service filing. Proposed: reject |
| A4 | Vultr / DigitalOcean / Linode, Tokyo or Singapore | about $5-6/month | Hourly billing, good docs | Routes into mainland China often poor or unstable |

**B. Where the PWA is served**

- B1 *(recommended, keeps the 2026-12-10 decision)*: GitHub Pages, as prepared. Yuhan's own checks found `*.github.io` reachable from mainland China, sometimes slow.
- B2 (fallback if the reachability test below finds Pages too slow): Caddy on the VPS also serves the built PWA, so the app and the API share one origin (no CORS). Costs a second deploy path for the web build; `release.sh` and `pages.yml` would need a sibling.

**C. Address for HTTPS**

Caddy gets its certificate from Let's Encrypt, which needs a host name pointing at the server.
- C1 *(recommended)*: a domain of our own (about $10/year; settles the "Domain" open question in §13). Bought outside the mainland registrars, so no 实名 or filing step is tied to it. An `api.` subdomain points at the VPS.
- C2: a wildcard DNS service such as `sslip.io` (`<ip>.sslip.io`), free, enough for a first test; shared Let's Encrypt rate limits, and the URL changes if the server's IP does.

**Order once chosen**: buy one month of A1 (2 GB) → `docker-compose.prod.yml` with Postgres, API, Caddy → snapshot import → reachability test from mainland China (people Yuhan knows there, plus an online multi-city HTTP check) → only then a year's plan, the Pages go-live and `v0.2.0`.

### 11.2 Static mode: the PWA on Pages without a server (decided 2026-12-10)

**Decided (Yuhan, 2026-12-10)**: data source (a), the release asset pinned by hash; the `pages.yml` change; the ROADMAP split 2a/2b; `archive.json` is **not** precached (the smaller takedown exposure); the notice wording as drafted. Asset name: `archive.json` (Claude's pick, was open).

**Why.** The ¥24 aliyun Hong Kong plan (§11.1 A1) was sold out on 2026-12-10, and Yuhan asked (2026-12-10) to go live on GitHub Pages first, without a server and without search: reading by year and source, in time order, which is the core use (§1). The server (§11.1) and search come back in a later step; nothing here is thrown away then.

**What the visitor gets**: the cover, the year strip, reading from the start (从头读起), the year view and the filter sheet's list filters (years, source, order), every post page with 更早 / 更晚, About. Not: the search box, keyword and regex search.

**Size** (measured on the dev database, 2026-12-10, 325 documents): text 31.7 KB, titles 1.0 KB, media lists 144 KB (UTF-8, before JSON overhead). The whole archive fits in **one data file**, probably 200-300 KB, well under 100 KB compressed (both **estimates**; the export test prints the real size). One file means one request, then every screen works from memory. Splitting (one file per year) waits for a source that makes it large (Phase 4).

**Technique: a snapshot of the API's own answers.** The browser does not get a second copy of the backend's logic; it gets the answers the API would have sent, written out once by the backend's own code.
- `fanchive export-static --out FILE` (no server, reads `DATABASE_URL`) writes one JSON file, `archive.json`:
  - `sources`: exactly `list_sources()` (`/api/sources`);
  - `documents`: `get_document()` for every id, so the §5.3 privacy rules and the field whitelist (§8.2, "never sent") apply by construction, and `prev_id` / `next_id` are the API's;
  - `rows`: one list row per document, made by `search()` with an empty query (§7.1 allows it), `sort=oldest`, paged through, so snippets, `image_count` and `video_count` are the API's; plus each row's Asia/Shanghai `year`, computed by the backend (the browser never decides which year a post at midnight belongs to);
  - `version`, `exported_at`, and the API's OpenAPI version, so the PWA refuses a file it does not understand.
- **Order is never recomputed in the browser.** `rows` is already in the API's `oldest` order (`published_at`, then `id`); `newest` is that list reversed, which is the API's `newest` order exactly (same key, no ties, §7.2). The browser only filters (year range, source, platform, role, lang: plain equality on fields the backend wrote) and slices pages. A test checks the reverse against `search(sort=newest)`.
- Response models are reused, not redeclared: `archive.json` is a pydantic model built from `SourceOut`, `DocumentOut` and `SearchResult`, and its JSON Schema goes into `web/openapi.json` (as a component), so `generated/api.ts` types it and a renamed field is a type error in the PWA too. The existing drift test covers it.

**In the PWA** (`web/src/api/`):
- **One switch, at build time**: `VITE_API_BASE` set = API mode (as now); unset in a production build and `VITE_STATIC_DATA` set = static mode. Neither in production = the build fails (today an unset base would silently call `/api` on Pages and show errors on every screen). Dev keeps the proxy.
- `client.ts` keeps its three functions. In static mode `fetchSources`, `fetchDocument` and `fetchSearch` answer from `archive.json` (fetched once, kept in memory); screens do not change. An unknown id is the same 404 state as now.
- `fetchSearch` in static mode accepts only a query with no `all`/`any`/`not`/`regex`; anything else is a typed `SearchUnavailable` error, drawn by the existing error mapping (`api/errors.ts`) as "这个版本只能按年份和来源浏览，搜索稍后上线" (wording for Yuhan's review), with a link to the same years without the terms. That covers an old shared link with `?all=...`.
- The search box on Home and the search bar on `/search` are hidden in static mode; the year strip, 从头读起 and the filter sheet stay. About says this version is browse-only.
- **Offline**: unchanged rule (no runtime caching, 9.2 7d): the shell works offline, `archive.json` does not. Precaching it would put the whole archive on every visitor's phone, which is a takedown question first (below), so it waits for Yuhan.

**Where the data comes from at deploy time.** The Pages workflow runs on GitHub, which has no database. Two ways; **recommended: (a)**.
- (a) **A release asset, pinned by hash in the repo.** At release, `fanchive export-static` runs locally; Yuhan attaches `archive.json` to the GitHub Release of the tag (web UI; `gh` is not installed); the commit contains only `web/static-data.sha256`. `pages.yml` downloads the asset, refuses it unless its SHA-256 equals the committed one, puts it in `dist/`, then deploys. The reviewed commit decides which data goes out, and the data stays out of git history: a takedown is delete the asset, export again, new hash, redeploy.
- (b) Commit `archive.json` into the repo. Simplest, no manual upload; but the full text enters git history for good, and removing it later means rewriting history (a red line, and forks keep it anyway). Rejected unless Yuhan prefers simple over takedowns.

**Takedowns, stated honestly**: in static mode anyone can download the whole archive in one request, and a removed post stays in copies already downloaded. A server has the same problem one page at a time. ETHICS "Publishing" gets a line saying so.

**Changes to existing decisions** (each needs Yuhan's OK):
- §13 rejected "a static JSON export searched in the browser" because it is a second search implementation. Static mode has **no search**, and filtering is equality on backend-written fields, so that objection does not apply. In-browser keyword search stays a proposal (PROPOSALS.md), not part of this step.
- `pages.yml` (**CI/CD change**): `FANCHIVE_API_BASE` becomes optional; without it the workflow needs the release asset and builds static mode. Still manual, still `main` + `v*` tag only.
- ROADMAP Phase 2 splits: **2a** static mode on Pages, release `v0.2.0`; **2b** the server (§11.1) with search, `v0.3.0`. The §11.1 choices wait for 2b.

**Tests** (mutation-verified as usual): backend: the export's documents equal `get_document()` for each id, its rows equal `search()` pages, `newest` = reversed `oldest`, no "never sent" field anywhere in the file (the OpenAPI guard walks the new component), a withheld fan row (test database) exported with `text` null. Web: static `fetchSearch` filters and pages like the API on a fixture made by the export (not hand-written), refuses terms with `SearchUnavailable`, unknown id 404; the build fails with neither switch; the search box absent in static mode. Workflow: the hash check run locally on a good and a tampered file. Then the real build in Edge under `/fanchive/` with no server running.

**Settled since the draft**: the asset is named `archive.json`; it is not precached (above).

**Changed in the build** *(build, 2026-12-10)*:
- **Size, measured**: 517 KB, 107 KB gzipped (the estimate above was low): documents 345 KB, of which media lists 136 KB; rows 172 KB, since snippets repeat each text's start. Pages serves it gzipped. Splitting still waits for Phase 4.
- **"Neither switch fails the build" moved from Vite to `pages.yml`.** A local `npm run build` with neither variable is legitimate (preview through the `/api` proxy), and so is the CI web job's build. Vite refuses only a build with **both** set (`modeGuard` in `vite.config.ts`); `pages.yml` picks the mode from `FANCHIVE_API_BASE` (set and https = API mode, unset = static mode) and never builds without one.
- **The hash check is a script**, `scripts/fetch_static_data.sh URL HASH_FILE OUT`, so it runs locally on good and tampered files. `pages.yml` copies the file into `dist/` after the build, so the service worker's precache list never contains it.
- **Web fixture**: `web/src/api/fixtures/archive.json` is written by `scripts/fixtures/make_static_archive.py` (synthetic posts in the test database, then the real `build_archive`); a backend test validates it against `Archive`, so a renamed field fails there.
- `fanchive export-static --sha256-out FILE` writes the hash file; the release steps are in CONTRIBUTING "Release".
- **The offline message says what static mode loses** (Yuhan, 2026-12-10): API mode keeps 应用本身可以打开，但搜索需要联网。; static mode says 应用本身可以打开，但浏览和阅读需要联网。, since there every year view and post comes from `archive.json`, which is not cached. `ErrorCard` picks the body by `IS_STATIC`.

### 11.3 Phase 2b on AWS Lightsail, Stockholm (draft 2026-12-11, open for Yuhan)

**Why Stockholm.** Yuhan has AWS's free plan: $100 credit, ends 2027-06-10 (182 days on 2026-12-11), after which AWS closes the account and keeps data 90 days. The free plan creates resources only in Stockholm (eu-north-1); other regions need the paid plan. Stockholm is far from mainland China (about 250-350 ms per request, an **estimate**; reachability **unverified**). Plan: build and test the whole server here at no cost; the reachability test decides whether it serves the demo or we move (paid AWS Hong Kong, or §11.1 A1). Nothing below is tied to AWS: moving = same compose file + a database dump.

**Server (created by Yuhan, 2026-12-11).** Lightsail `fanchive-1`, Ubuntu 24.04, general purpose dual-stack, 2 GB / 2 vCPU / 60 GB, $12/month (6 months = $72, inside the credit). Static IPv4 `16.192.29.119` (`fanchive-ip`), IPv6 enabled. Lightsail firewall: 22, 80, 443 from any IPv4/IPv6. SSH key `~/.ssh/fanchive_lightsail` (made on her laptop; private half never leaves it). No automatic snapshots (data is rebuildable from the laptop).

**Batches**
- **2b-1 Bring-up.** `backend/Dockerfile` (python:3.12-slim + uv, `uv sync --locked --no-dev`, non-root user, `fanchive serve --host 0.0.0.0`); `docker-compose.prod.yml`: `db` (postgres:16, no published port, named volume), `api` (built from the checkout, reads env, waits for `db` healthy), `caddy` (caddy:2, the only service publishing 80/443, `reverse_proxy api:8000`, certificate from Let's Encrypt); `deploy/Caddyfile`; `.env.prod.example` (names only). On the server: Docker Engine from Docker's apt repository; the public repo cloned at a release tag in `/opt/fanchive`; `.env` written on the server with generated passwords (never in the repo, never sent back); database copied as `pg_dump -Fc` of the dev database (schema, `alembic_version` and rows) → `scp` → `pg_restore`, then `alembic upgrade head` as a no-op check. Address: `16-192-29-119.sslip.io` (C2) first; a domain later changes one env value (`API_HOST`). Checked first on the laptop with the same compose file (Caddy on `localhost`, its internal certificate), then on the server.
- **2b-2 Reachability.** From mainland China: people Yuhan knows, plus an online multi-city HTTP check, against `/api/health` and one search. Result decides stay / move (Yuhan).
- **2b-3 Rate limiting, backups.** Per-IP limit on `/api/search` inside the API (uvicorn `--proxy-headers` trusting only the Caddy container's network, so the client address comes from Caddy's `X-Forwarded-For`, not from any sender, §8); numbers planned in that batch. Nightly `pg_dump` on the server, last 7 kept; the laptop keeps the source of truth.
- **2b-4 Go-live, `v0.3.0`.** `API_CORS_ORIGINS=https://byhanita.github.io` on the server; repository variable `FANCHIVE_API_BASE` → `pages.yml` builds API mode (search back); release asset no longer needed.

**Deploying a new version** (manual until it has run twice, then a script): on the server `git fetch --tags && git checkout vX.Y.Z && docker compose -f docker-compose.prod.yml up -d --build`.

**Every SSH session and every change on the server is Yuhan's OK** (acting outside this machine).

**2b-1 done (2026-12-11, Yuhan's OK for the plan and the SSH sessions).** Changed in the build *(build)*:
- The checkout on the server is `git archive` of a local commit piped over SSH into `/opt/fanchive` (`DEPLOYED_COMMIT` records which), not a clone at a tag: the deploy files were not pushed or tagged yet. From `v0.3.0` on: a clone at the tag.
- The env file is `.env.prod` from `deploy/env.example` (the name `.env.prod.example` would be refused by `check_tracked.sh`).
- Docker 29.10.2 + compose plugin from Docker's apt repository; `ubuntu` in the `docker` group; `unattended-upgrades` was already on.
- SSH: Lightsail installed its own default key; Yuhan added `fanchive_lightsail.pub` through the browser console. Her key has a passphrase, so Claude's sessions go through an `ssh-agent` she unlocks (`SSH_AUTH_SOCK=~/.ssh/agent.sock`, 8 h).

Verified from the laptop over the internet: Let's Encrypt certificate for `16-192-29-119.sslip.io` (until 2027-03-11); `/api/health` 200, search 忘 5 hits, about 0.06 s from Sweden; CORS header only for `https://byhanita.github.io`; HTTP 308 to HTTPS; `/` 404; 5432, 8000 and Caddy's 2019 closed from outside; database `alembic_version` 0002, 51 + 274 documents; about 130 MB RAM for the three containers. **Not verified**: IPv6 from outside (the laptop has no IPv6 route; on the server itself it answers 200); anything from mainland China (2b-2).

**2b-2 online check (2026-12-11, Yuhan's OK).** Globalping (public probe network, api.globalping.io), 12 probes in mainland China per run: Beijing, Shanghai, Hangzhou, Nanjing, Wuxi, Jiaxing, Wuhan, Changsha, Chengdu, Chongqing, Shenzhen, Guilin, Baoji; networks China Unicom (4837, 17621), China Telecom (4134), China Mobile (56048, 56041), Alibaba, Tencent, Volcano Engine. `/api/health`: 12 of 12 answered 200. `/api/search?all=厉娜`: 12 of 12 answered 200 with the full body (86 hits). Measured on a fresh connection: round trip about 0.2 s (TCP, TLS and first byte each 0.17-0.26 s), whole request 0.6-1.0 s on 8 probes, 1.3-3.2 s on 4, where the TCP connect alone took 1.2-2.2 s (a lost packet and retry, likely). Not measured: home broadband and mobile networks (probes sit mostly in data centres), repeated requests over one connection, the PWA itself from China, and stability over days (one run each). Reading: the server is reachable and the round trip suits search; the slow connects say it is worth keeping the PWA's request count low. Stay or move: Yuhan's call, after people she knows have tried it.

**2b-2 result (Yuhan, 2026-12-11).** A friend of hers in mainland China opened the search URL on her phone: very fast. Decision: **stay on this server**. Both saw the raw JSON as mojibake in Safari: the API sends `Content-Type: application/json` with no charset (Starlette adds one only to `text/*`), and Safari on a Chinese-locale phone then guesses GBK. The bytes are UTF-8 and the PWA is unaffected (`fetch().json()` always decodes UTF-8); fixed in 2b-3 for people who open the API in a browser.

**2b-3 details (Yuhan's OK, 2026-12-11).**
- **Measured first** (server, 2026-12-11): a client over IPv6 reaches Caddy as `172.18.0.1`, Docker's gateway, because the compose network has no IPv6 and Docker's userland proxy forwards the connection; over IPv4 the real address arrives. A per-IP limit would put every IPv6 visitor (most of China's mobile users) into one bucket. Fix: the compose network gets IPv6 (`enable_ipv6`, ULA subnet `fd00:fa::/64`, IPv4 `172.30.0.0/24`), so Docker NATs IPv6 like IPv4 and keeps the source address. Caddy gets fixed addresses `172.30.0.10` / `fd00:fa::10`.
- **Client address**: uvicorn's proxy-header support, trusting only Caddy's two addresses (`fanchive serve --forwarded-allow-ips`, set in the compose file). Caddy replaces any `X-Forwarded-For` a client sends (it trusts no upstream proxy), so the header cannot be forged from outside. Without the flag uvicorn keeps its default (trust `127.0.0.1` only).
- **Limit**: token bucket per client in the API process (one uvicorn process, so memory is enough; no Redis). Key: the IPv4 address, or the IPv6 `/64` (one home or phone usually gets a whole `/64`). Only `/api/search` (year views are searches too); documents, sources and health are cheap primary-key or tiny queries. Defaults: 30 requests burst, refilled at 30 per minute (`SEARCH_RATE_PER_MINUTE`, `SEARCH_BURST`, whole numbers above 0). A reader paging and tapping years stays far below; a script gets one search every 2 s, each bounded by the 2 s statement timeout. Repeated identical searches within 60 s come from the browser's cache (`max-age=60`) and cost nothing. At most 10000 buckets kept, least recently used dropped first (an evicted client starts full again: an attacker with many `/64`s can reset buckets, accepted for a demo). Known cost: many fans behind one carrier NAT share an IPv4 bucket.
- **Over the limit**: `429`, `Retry-After` in whole seconds, body `{detail, type: "rate_limited"}` (the 503 body's shape, a new `type`), `no-store`, CORS headers present (raised inside the app, so the PWA can read it). Declared on `/api/search` in OpenAPI. PWA: new problem kind `rate_limited` with its own message (zh/en drafted by Claude; Yuhan approved the zh on 2026-12-11 as 搜索太频繁了，请等几秒再试。, shown as the card's title and body).
- **Charset**: every `application/json` response gets `; charset=utf-8` in a middleware (not a response class: that would change the OpenAPI content keys the web types are generated from).
- **Backups**: `deploy/backup.sh`, run nightly at 03:15 server time by the `ubuntu` user's crontab: `pg_dump -Fc` through `docker compose exec` into `/home/ubuntu/backups/fanchive-<UTC stamp>.dump`, written to a temporary name and renamed only after `pg_restore --list` reads it; then all but the 7 newest deleted; a log line per run in `/home/ubuntu/backups/backup.log`. Restore = the `pg_restore` command under Commands. The laptop stays the source of truth.
- **Deploy**: `git archive` of the commit over SSH as in 2b-1, then `docker compose down` (the network must be recreated with the new subnets; volumes stay) and `up -d --build`.
- **Checks**: unit tests for the bucket, the key and the settings (mutation-verified); the API test for 429, `Retry-After`, CORS and the charset; on the server, the IPv4/IPv6 netstat test again (the API's access log must show the real address for both), a burst of 31 searches gives one 429, and one backup run by hand.

**2b-3 done (2026-12-11).** Commit db1c101, deployed by `git archive` (`DEPLOYED_COMMIT`), stack recreated with `down` + `up -d --build` (volumes kept); a backup taken before. Verified on the server: the network has IPv6 (`172.30.0.0/24`, `fd00:fa::/64`); the API's access log shows the real client for IPv4 and for IPv6 (sent to the server's own IPv6 address with `curl --resolve`); a forged `X-Forwarded-For: 1.2.3.4` is logged as the real sender; from the laptop 31 searches 200, the 32nd 429 with `Retry-After: 1`, the CORS header, `no-store`; every JSON response says `charset=utf-8`. Backups: crontab `15 3 * * *` (server clock UTC); two runs by hand, one in cron's bare environment (`env -i`), 98991 bytes each; the newest restored into a scratch database: 325 documents, `alembic_version` 0002, scratch database dropped. Local: backend 388 tests (with the test database), 25 of 25 Python mutants red after two tests were fixed (the burst cap and the `Retry-After` rounding were never reached by the tests that named them); web 316 tests, 3 of 3 mutants; `backup.sh` in a harness with a fake `docker compose`, 8 mutants, 7 red, the survivor equivalent (`cp` for `mv`: the exit trap deletes the temporary file either way). *(build)* Found: `16-192-29-119.sslip.io` has **no AAAA record**, so every visitor reaches us over IPv4 today; the IPv6 fix takes effect with our own domain. **Not verified**: the first nightly cron run (2026-12-12 03:15 UTC: check `~/backups/backup.log`); the 429 message in the PWA in a real browser (jsdom only); how many fans share one carrier-NAT address.

**2b-4 details (Yuhan: "push to dev and go ahead", 2026-12-11).** No code change: the API-mode build exists since 7b and `pages.yml` picks it when `FANCHIVE_API_BASE` is set (§11.2). Steps:
1. Version 0.3.0 (`backend/pyproject.toml`, `uv.lock`, `web/openapi.json`, `web/package.json`, `web/package-lock.json`), CHANGELOG `## 0.3.0`, README en/zh status lines; push `dev`, CI green.
2. `scripts/release.sh 0.3.0`; push `main`, `v0.3.0`, `dev`.
3. Server: `/opt/fanchive` becomes a git checkout of the tag in place (`git init`, fetch the tag, `checkout -f`; same tree as the running db1c101 apart from the version and docs, `.env.prod` is ignored by git so it stays), then `up -d --build`. `API_CORS_ORIGINS=https://byhanita.github.io` is already set (checked: the search answer carries `Access-Control-Allow-Origin` for that origin).
4. GitHub Release `v0.3.0` with the CHANGELOG section, and **the same `archive.json` as v0.2.0 attached** (its hash still equals `web/static-data.sha256`, the database has not changed). That is the rollback: delete the variable and run **pages** again, and the tagged commit builds static mode.
5. Repository variable `FANCHIVE_API_BASE=https://16-192-29-119.sslip.io` (no trailing slash), then the **pages** workflow on `main`.
6. Check on `https://byhanita.github.io/fanchive/` in headless Edge: the search box is back, a search answers from the server (no CORS error), a post opens, About has no browse-only line.

Known: the API address is the sslip.io name; a domain later means a new variable value and a rebuild of the PWA (the address is baked in at build time).

**2b-4 done: `v0.3.0` live (2026-12-11, Yuhan: "yes go release").** `dev` 46011b9 CI green (run 48746907837); `release.sh 0.3.0`: `main` 2ed66b9, tag `v0.3.0`, merged back into `dev` fe46f93; all pushed. Server: backup first (98991 bytes), `/opt/fanchive` is now a git checkout of `v0.3.0` (only `DEPLOYED_COMMIT` untracked, `.env.prod` ignored), `up -d --build --wait` all healthy; `/api/openapi.json` says 0.3.0; a search from origin `https://byhanita.github.io` answers 200 with that `Access-Control-Allow-Origin` and `charset=utf-8`. GitHub Release `v0.3.0` with the v0.2.0 `archive.json` (rollback); variable `FANCHIVE_API_BASE` set; pages run 48747270779 green, its log says `API: https://16-192-29-119.sslip.io`. Live check, headless Edge at 390 px: search box on the home page, 忘 gives 5 marked hits, a post opens, About has no browse-only line, service worker in control, every `/api/` call 200 from the server. Seen: one console 404 for `https://byhanita.github.io/favicon.ico` (the browser's own probe at the domain root, outside `/fanchive/`; harmless). Deploy from now on: on the server `git fetch --depth 1 origin tag vX.Y.Z && git checkout -f vX.Y.Z`, `DEPLOYED_COMMIT`, `up -d --build --wait`. **Not verified**: the live app on a phone, and from mainland China.

## 12. Quality and CI

- Python: ruff (lint + format), mypy (`--strict` on `src/`, tests not type-checked: TECH_NOTES), pytest. Parsers are tested **only** against fixtures; CI never calls live platforms.
- Web: eslint, tsc, vitest, build.
- Integration tests run against Postgres in a CI service container (`postgres:16`, the compose image; database `fanchive_test`; a throwaway password written in the workflow, no secret: the container lives only for the job and listens only on the runner).
- CI runs on every push. Nothing merges into `dev` or `main` red. See [CONTRIBUTING.md](../CONTRIBUTING.md).

## 13. Open questions

- **Baidu mirror coverage**: earliest item date; whether it holds the 2009–2015 posts at all. If it does not, a direct Weibo adapter moves up from Phase 4. **Answered 2026-12-06: it does not** (273 items, 2018-12-07 to 2026-12-02; SOURCES.md). **Decided 2026-12-06 (Yuhan):** the demo stays as is, with the 2010–2018 gap; `weibo_user` becomes the first Phase 4 source instead of entering the demo.
- Which VPS provider and region (API hosting itself is decided: §11). To be discussed at the start of Phase 2, not before (decided 2026-12-06). Options drafted in §11.1 (2026-12-10); static mode on Pages first, server later: §11.2 (decided 2026-12-10). Rejected alternatives: a free PaaS tier (reachability from China unknown for each provider), and a static JSON export searched in the browser (a second search implementation that can disagree with the SQL one, and the Phase 3 agent still needs a server).
- Later sources: official Weibo uid (for a direct adapter), studio/fan club accounts, media sites for 2006–2008, mangou.dev permission, how much of the Tieba bar beyond 精华.
- Domain.
