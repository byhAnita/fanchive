# CLAUDE.md

Context for Claude Code and Codex working in this repo.

## Pick up here — 2026-12-06

- Written by: Claude Code. Branch `dev`; `main` holds only an empty root commit (GitHub shows it empty until the first release merge). Remote `origin` = github.com/byhAnita/fanchive, **public, and staying public** (Yuhan, 2026-12-06): never commit anything that should not be world-readable.
- Done (docs): design review; demo scope = two of 厉娜's own accounts (`role=idol`); roadmap; branch model; MIT `LICENSE`; data-flow diagrams in `docs/DATAFLOW.md` (render checked locally and on GitHub by Yuhan); README in en and zh. Decided: VPS choice at the start of Phase 2; UI sketch after the search API works.
- Done (Phase 0 skeleton, 2026-12-06): `backend/` uv package (src layout, console script `fanchive`, ruff + pytest), `docker-compose.yml` (Postgres 16, localhost only), `.github/workflows/ci.yml` (tracked-files guard, `uv sync --locked`, ruff, pytest), `scripts/check_tracked.sh`. Why each choice: `docs/TECH_NOTES.md`.
- Verified: `uv run ruff check`, `ruff format --check`, `pytest` (1 passed) in `backend/`; the packaging test fails when the entry point is broken; `check_tracked.sh` fails on a tracked `data/` file, `.env`, `backend/.env.local` and `cookies-*.txt`, passes on `.env.example` (scratch clone); `docker compose config` passes with `.env.example` and fails loudly without values; `docker compose up -d --wait db` reaches healthy, `select version()` returns PostgreSQL 16.16, port bound to 127.0.0.1 only; first CI run on GitHub passed (fec66c5, actions run 47623614174).
- Not verified: Baidu mirror date range, completeness of long posts, cursor pagination (read in the bundle, never seen returning items). List endpoint found, see `docs/SOURCES.md`.
- Done (Sina blog spike, 2026-12-06): `scripts/spike/sina_blog.py` (stdlib only; run `uv run --no-project python scripts/spike/sina_blog.py`). 51 posts, 2007-03-16 to 2010-03-08, all UTF-8, server-rendered, no token. Verdict go. Details and parser traps (lazy `real_src` images, truncated `http://s8/...` image links, post pages without charset header): `docs/SOURCES.md`.
- Skipped on purpose: `Makefile` (Windows has no `make` by default; the commands below are enough), mypy (ROADMAP Phase 1 CI item, once there is code to type-check).
- Next action: **blocked on Yuhan's decision.** The Baidu list call needs a page-issued token (`Hmery-Time` cookie echoed as `Tenger-Mhor`); replaying it by hand was stopped as a possible access-control bypass (ETHICS.md). Options: (a) a real browser (Playwright driving the installed Edge) loads the page and scrolls at human pace while the spike records responses; (b) ask the mangou.dev owner first: **done 2026-12-06**, they replayed the token with curl (Yuhan relayed it; their method not seen in detail); (c) move the direct Weibo adapter (own login) up; (d) Claude's recommendation: Yuhan scrolls the page once by hand in a private (logged-out) browser window and exports the network log as a HAR file into `data/raw/baidu_mirror/`; the adapter parses the HAR offline, so no script talks to Baidu. Replaying the token with curl would contradict ETHICS.md as written; if Yuhan chooses it, change ETHICS.md first. The Sina blog spike is done (go). Independent of the Baidu decision, the next unblocked step is Phase 1 groundwork for the `sina_blog` adapter, after Yuhan confirms.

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
```

Planned (Phase 1): `uv run fanchive crawl --pack ../packs/lina.yaml --source lina_blog`; `cd web && npm install && npm run dev`.

## Conventions

- Git: `main` = what users run, never a direct commit, only `--no-ff` merges, tagged on release. `dev` = default working branch, direct commits fine. `feat/<slug>` from `dev` for work worth abandoning; `hotfix/<slug>` from `main`. After every release, merge `main` back into `dev`. Conventional Commits. See `CONTRIBUTING.md`.
- One `normalize()` for documents and queries; it must keep `len(text_norm) == len(text)` (DESIGN §6).
- Regex search uses `~*`; never lower-case a pattern.
- Adapters implement the `Source` protocol in `sources/base.py`. `parse()` is pure and tested on fixtures in `backend/tests/fixtures/`.
- Save every raw response to `data/raw/` before parsing.
- Schema changes need an Alembic migration.
- Store times in UTC; parse platform times as Asia/Shanghai.
- Search uses `text_norm`; display uses `text`.

## Do not

- Call live platforms in tests or CI.
- Commit anything under `data/`, `.env`, cookies or API keys.
- Bypass captchas or access controls, or raise crawl rates to speed things up.
- Copy code from MediaCrawler (non-commercial license).
- Add new infrastructure (search engines, vector DBs, queues) without an ADR in `docs/adr/`.
