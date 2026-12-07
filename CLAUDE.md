# CLAUDE.md

Context for Claude Code and Codex working in this repo.

## Pick up here — 2026-12-07

- Written by: Claude Code. Branch `dev`; `main` holds only an empty root commit (GitHub shows it empty until the first release merge). Remote `origin` = github.com/byhAnita/fanchive, **public, and staying public** (Yuhan, 2026-12-06): never commit anything that should not be world-readable.
- Done (docs): design review; demo scope = two of 厉娜's own accounts (`role=idol`); roadmap; branch model; MIT `LICENSE`; data-flow diagrams in `docs/DATAFLOW.md` (render checked locally and on GitHub by Yuhan); README in en and zh. Decided: VPS choice at the start of Phase 2; UI sketch after the search API works.
- Done (Phase 0 skeleton, 2026-12-06): `backend/` uv package (src layout, console script `fanchive`, ruff + pytest), `docker-compose.yml` (Postgres 16, localhost only), `.github/workflows/ci.yml` (tracked-files guard, `uv sync --locked`, ruff, pytest), `scripts/check_tracked.sh`. Why each choice: `docs/TECH_NOTES.md`.
- Verified: `uv run ruff check`, `ruff format --check`, `pytest` (1 passed) in `backend/`; the packaging test fails when the entry point is broken; `check_tracked.sh` fails on a tracked `data/` file, `.env`, `backend/.env.local` and `cookies-*.txt`, passes on `.env.example` (scratch clone); `docker compose config` passes with `.env.example` and fails loudly without values; `docker compose up -d --wait db` reaches healthy, `select version()` returns PostgreSQL 16.16, port bound to 127.0.0.1 only; first CI run on GitHub passed (fec66c5, actions run 47623614174).
- Not verified: Baidu mirror completeness of long posts, reposts, images.
- Done (Sina blog spike, 2026-12-06): `scripts/spike/sina_blog.py` (stdlib only; run `uv run --no-project python scripts/spike/sina_blog.py`). 51 posts, 2007-03-16 to 2010-03-08, all UTF-8, server-rendered, no token. Verdict go. Details and parser traps (lazy `real_src` images, truncated `http://s8/...` image links, post pages without charset header): `docs/SOURCES.md`.
- Skipped on purpose: `Makefile` (Windows has no `make` by default; the commands below are enough), mypy (ROADMAP Phase 1 CI item, once there is code to type-check).
- Done (Baidu mirror spike, 2026-12-06): Yuhan decided to send the visitor token back (exception written into `docs/ETHICS.md` first; the mangou.dev developer did the same with curl). `scripts/spike/baidu_mirror.py` (stdlib; `uv run --no-project python scripts/spike/baidu_mirror.py [MAX_PAGES]`) pages all 273 items in 28 requests. **Earliest item 2018-12-07**: the mirror has none of her 2009–2018 Weibo posts. No Weibo `mid` in items. Details: `docs/SOURCES.md`.
- Decided (Yuhan, 2026-12-06): demo stays as is, both accounts whole (blog 2007–2010, mirror 2018–2026, gap 2010–2018); `weibo_user` is the first Phase 4 source. This widened the DESIGN §1 non-goal and the pack `range` to 2026 (DESIGN "Demo scope"). Phase 0 is complete.
- Yuhan OK'd the Phase 1 order of work (`docs/ROADMAP.md`). `dev` pushed through 8432512 (step 4b) on her OK, 2026-12-07; the CI-database commit (b87c490) and the step 5a commit after it are **unpushed**. Pushing needs Yuhan's OK each time.
- Done (Phase 1 step 1, 2026-12-06): `models.py` (`SourceConfig`, `MediaRef`, `Document`: DESIGN §4.1 note), `sources/base.py` (`RawItem`, `Source` protocol, registry with discovery; DESIGN §5.1 changed: crawl context goes to `iter_raw`, not the constructor), `normalize/encoding.py`, `normalize/dates.py`, `sources/sina_blog.py` (`parse()`, `parse_list()`). Fixtures: `backend/tests/fixtures/sina_blog/` (made by `scripts/fixtures/trim_sina_blog.py`; expected values hand-written in `expected.json`). New dependencies: pydantic, beautifulsoup4, lxml, tzdata (Windows has no zone database). Why each: `docs/TECH_NOTES.md`.
- Verified: ruff, ruff format, pytest (28 passed); 22 mutations, each red against its test, run twice with `PYTHONDONTWRITEBYTECODE=1` (one run without it showed a false survivor, likely stale bytecode, **unverified**); trim script re-run gives byte-identical fixtures; no non-ASCII in `backend/` or `scripts/fixtures/` Python source.
- Known: `scripts/spike/*.py` (committed earlier) contain non-ASCII in two regexes; left as is, they are frozen spike records.
- Done (Phase 1 step 2, 2026-12-06): `normalize/text.py`, `normalize()` and `simplify()` per DESIGN §6 (rewritten first: per-character t2s/NFKC/case-fold, whitespace mapped not collapsed, emoji-code rule from the mirror's real codes, offsets in code points, `text_norm` is derived). Package: official `opencc` 1.4.2 (wheels for Windows and manylinux; `opencc-python-reimplemented` clashes on the import name). Dev dependency `hypothesis`. Why: `docs/TECH_NOTES.md`; mirror emoji codes and link placeholders: `docs/SOURCES.md`.
- Verified (step 2): ruff, ruff format, pytest (49 passed); 22 mutations, 21 red on two clean runs, the survivor an equivalent mutant (one-to-one guard seen through `simplify()`, unreachable because t2s alone never returns two characters).
- Not verified: whether the Sina blog has `[转载]`-style bracketed titles that the emoji rule would blank (only 2 posts saved); where the mirror keeps the URLs behind `[网页链接]`.
- Done (Phase 1 step 3, 2026-12-06): DESIGN §5.5 written first. `packs.py` (safe_load + per-adapter models; four disabled pack sources lacked `name`, added), `fetch/` (`limiter.py` 3 s floor, `http.py` retries/stop rules, `store.py` run folders + `manifest.jsonl`, `context.py` `ctx.get()` with replay), `crawl.py`, `sina_blog.iter_raw()`, `fanchive crawl`. `since/until` dropped from `iter_raw()` until a source needs them. New dependencies: httpx, pyyaml. Why: `docs/TECH_NOTES.md`.
- Verified (step 3): ruff, ruff format, pytest (112 passed); 53 mutations, 53 red (5 tests added because writing the mutation list showed behaviour with no test); no non-ASCII in Python source; real crawl `uv run fanchive crawl --pack ../packs/lina.yaml --source lina_blog --data-dir ../data`: 53 fetched, 0 not found, 2 min 37 s, run `data/raw/sina_blog/lina_blog/20261206T091348Z/`; all 51 posts parse, no `[...]` codes in the blog (SOURCES.md).
- Not verified (step 3): `Retry-After` in HTTP-date form (ignored by design, fixed wait applies); a real 429/5xx from Sina (none seen); whether `album.sina.com.cn/pic/` image URLs still serve.
- Done (Phase 1 step 4a, 2026-12-06): DESIGN §4.2/§4.3 written first (unique key `(source_key, external_id)` instead of `(platform, external_id)`; text + CHECK instead of ENUM; length rule as a CHECK; `parent_id`/`thread_id`/`about_period` deferred; `crawl` stays file-only, `load` records the run in `crawl_runs`; `sources` holds only loaded sources). `db/tables.py`, `alembic.ini`, `db/migrations/` with `0001_initial_schema.py` (hand-written). New dependencies: sqlalchemy, alembic, psycopg[binary]. Why: `docs/TECH_NOTES.md`.
- Verified (step 4a): ruff, ruff format, pytest (117 passed); `alembic upgrade head --sql` renders (offline, no database); drift test migration vs tables.py, 11 of 11 mutants red. **The migration has run on no database.**
- Yuhan OK'd the schema choices, 2026-12-06. Done (Phase 1 step 4b, 2026-12-06): DESIGN §4.3 first (run choice, checks before the transaction, connection, test database rules). Migration 0001 applied to `fanchive` (dev) and `fanchive_test` (made with `createdb`). `load.py` (`read_run()` with no database, then one transaction), `db/engine.py` (10 s connect timeout), `RawStore.finished_run()`, `RawRun.responses()`, `fanchive load`. `CrawlSetupError` renamed `SourceSetupError` (`open_source()` shared by crawl and load). Integration tests in `tests/integration/`. Why: `docs/TECH_NOTES.md`.
- Verified (step 4b): ruff, ruff format; pytest 144 passed + 12 skipped without `TEST_DATABASE_URL`, 156 passed with it; 29 mutants red (28 in a scripted run, plus an autocommit `load` that fails only the rollback test); `check_tracked.sh`, `uv sync --locked`, no non-ASCII in Python source. Real load into the dev database: 51 inserted (2007-03-16 to 2010-03-08, 188 media refs; the 8 empty-text posts are photo posts with 3-10 images each), the reload 51 unchanged.
- Known (step 4b): `localhost` in `DATABASE_URL` hangs on this machine (IPv6 `::1` first, Docker Desktop never answers); measured 5.03 s to fall back with a 5 s timeout, 0.03 s with `127.0.0.1`. `.env.example` now says `127.0.0.1`; Yuhan's own `.env` still says `localhost` (editing `.env` is a red line; I overrode it in the shell). With the new 10 s timeout a `localhost` URL is slow, not stuck.
- Done (CI database, 2026-12-07, Yuhan's OK): `.github/workflows/ci.yml` gets a `postgres:16` service container (throwaway password in the workflow, no secret) and runs pytest with `TEST_DATABASE_URL` and `REQUIRE_TEST_DATABASE=1`; that flag turns the integration tests' skip into a failure, so a lost URL cannot leave CI green (DESIGN §4.3, §12).
- Verified (CI database): fresh `postgres:16` container with the CI env on port 5433: 158 passed; flag set and no URL: 12 errors; the guard's test, 3 of 3 mutants red (one first came out as SKIP, not red: NOTES-ENGINEERING). **Not verified: the workflow on GitHub itself** (needs a push).
- Done (Phase 1 step 5a, 2026-12-07): DESIGN §5.4 parse rules and SOURCES.md item facts first. `sources/baidu_mirror.py`: `parse_list()` (JSONP, `hasMore`, cursor) and `parse()` (one document per item; text from `origin_title`, `title` only for video items; images, or the video alone; refuses non-JSONP, `errno`, a refused call with `foe`, unknown `itemType`, a missing field). Registered; pack entry `lina_weibo_baidu` set `enabled: false` until `iter_raw()` exists. Fixtures by `scripts/fixtures/trim_baidu_mirror.py`, expected values hand-written in `expected.json`. Tests that used the mirror as the "no adapter" example now use a pack copy with `tieba_lina` enabled (`pack_with_tieba_on` in `tests/conftest.py`).
- Verified (step 5a): ruff, ruff format; pytest 174 passed + 12 skipped, 186 with `TEST_DATABASE_URL`; 26 of 26 parser mutants red plus 3 on the retargeted tests (one, `src` instead of `img_origin`, red only through the missing-field test: the two fields are equal on every posted image in the feed); trim script rerun byte-identical; `check_tracked.sh`; `uv sync --locked`; no non-ASCII in Python source.
- Found (2026-12-07, 3 live requests, SOURCES.md "Probe 2026-12-07"): with the `fanchive` user agent the mirror's home page is 3.9 KB, has the token but no profile or tab URL, and carries `foe.is_need_foe`; the list call still works with the spike's full parameter set (copied from the browser page) and fails with a minimal one. The token changed since 2026-12-06. Probing stopped there.
- Waiting for Yuhan: (1) change `localhost` to `127.0.0.1` in her `.env` and add `TEST_DATABASE_URL` (see `.env.example`); (2) OK to push b87c490 (CI database) and the step 5a commit, then check the first CI run; (3) how `iter_raw()` builds the list call: keep the honest user agent and send the parameter set copied from the spike's page as a constant (recommended), or send a browser user agent like the spike (would need an ETHICS.md change), or stop the mirror.
- Next action: after (3), Phase 1 step 5b, `iter_raw()` (DESIGN §5.4 "Open for `iter_raw()`": per-request headers in `ctx.get()`, the token sent back from the saved home page, stop on a refused call), then re-enable the pack entry, crawl, load.

## Project

Fanchive: crawl a small curated set of sources about an idol's early years into Postgres, then serve zh/en search through a FastAPI API and a PWA. First demo: 厉娜, about 320 documents from her own accounts (Weibo via a Baidu mirror, plus the Sina blog). Full design: `docs/DESIGN.md`. Data flow: `docs/DATAFLOW.md`. Plan: `docs/ROADMAP.md`. Sources: `docs/SOURCES.md`. Rules: `docs/ETHICS.md`. Why each technique: `docs/TECH_NOTES.md`.

## Layout

- `backend/src/fanchive/`: Python package (crawler adapters in `sources/`, pipeline, `search/`, `api/`, `agent/`)
- `web/`: React + Vite + TypeScript PWA
- `packs/`: YAML source packs (config only)
- `docs/`: all long-form docs
- `data/`: local only, git-ignored

## Stack

Python 3.12, uv, FastAPI, SQLAlchemy 2, Alembic, Postgres 16, httpx, OpenCC, pytest, ruff, mypy. Web: React, Vite, TypeScript, vitest. Docker Compose. GitHub Actions.

## Commands

```bash
cp .env.example .env                   # once; never commit .env
docker compose up -d --wait db         # Postgres 16 on 127.0.0.1:5432
cd backend && uv sync                  # install into backend/.venv
uv run ruff check && uv run ruff format --check && uv run pytest
bash scripts/check_tracked.sh          # same guard CI runs: no data/.env/cookies tracked
uv run --no-project python scripts/fixtures/trim_sina_blog.py   # rebuild blog fixtures from data/raw/ spike files
uv run --no-project python scripts/fixtures/trim_baidu_mirror.py   # rebuild mirror fixtures from data/raw/baidu_mirror/spike/
cd backend && uv run fanchive crawl --pack ../packs/lina.yaml --source lina_blog --data-dir ../data   # 53 requests, ~2.5 min; resumes an unfinished run, --new-run for a fresh one
cd backend && uv run alembic upgrade head --sql   # print the schema SQL, no database needed
cd backend && uv run alembic upgrade head          # apply migrations to $DATABASE_URL
docker compose exec db createdb -U fanchive fanchive_test   # once: the integration-test database
cd backend && uv run fanchive load --pack ../packs/lina.yaml --source lina_blog --data-dir ../data   # newest finished run into $DATABASE_URL
cd backend && TEST_DATABASE_URL=... uv run pytest  # also runs tests/integration/ (name must end in _test)
```

Planned (Phase 1): `cd web && npm install && npm run dev`.

## Conventions

- Git: `main` = what users run, never a direct commit, only `--no-ff` merges, tagged on release. `dev` = default working branch, direct commits fine. `feat/<slug>` from `dev` for work worth abandoning; `hotfix/<slug>` from `main`. After every release, merge `main` back into `dev`. Conventional Commits. See `CONTRIBUTING.md`.
- One `normalize()` for documents and queries; it must keep `len(text_norm) == len(text)` (DESIGN §6).
- Regex search uses `~*`; never lower-case a pattern.
- Adapters implement the `Source` protocol in `sources/base.py`. `parse()` is pure and tested on fixtures in `backend/tests/fixtures/`.
- Save every raw response to `data/raw/` before parsing.
- Schema changes need an Alembic migration.
- Load the shell from `.env` with `set -a && . ./.env && set +a`; nothing in the code reads `.env` itself.
- Store times in UTC; parse platform times as Asia/Shanghai.
- Search uses `text_norm`; display uses `text`.

## Do not

- Call live platforms in tests or CI.
- Commit anything under `data/`, `.env`, cookies or API keys.
- Bypass captchas or access controls (one narrow exception for visitor tokens: `docs/ETHICS.md`), or raise crawl rates to speed things up.
- Copy code from MediaCrawler (non-commercial license).
- Add new infrastructure (search engines, vector DBs, queues) without an ADR in `docs/adr/`.
