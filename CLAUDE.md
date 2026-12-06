# CLAUDE.md

Context for Claude Code and Codex working in this repo.

## Pick up here — 2026-12-06

- Written by: Claude Code. Branch `dev`; `main` holds only an empty root commit (GitHub shows it empty until the first release merge). Remote `origin` = github.com/byhAnita/fanchive (private); `main` and `dev` pushed.
- Done (docs only): design review; demo scope = two of 厉娜's own accounts (`role=idol`: Baidu Weibo mirror, Sina blog); new `idol` role tier above `official`; roadmap reordered (agent before more sources); global branch model; normalization and regex traps in DESIGN §6; probe results in `docs/SOURCES.md`; API on a small HK/JP/SG VPS, PWA on pages.dev / github.io / vercel.app.
- Verified: one GET to each demo source (SOURCES.md); `packs/lina.yaml` parses. No code exists.
- Not verified: Baidu mirror date range, list endpoint, completeness of long posts.
- Waiting for Yuhan: VPS provider (Phase 2); UI sketch + data-flow diagram before code. MIT `LICENSE` added (holder `byhAnita`).
- Next action: Phase 0 skeleton (`backend/` uv project, `docker-compose.yml`, CI), then the Baidu mirror spike in `scripts/spike/`.

## Project

Fanchive: crawl a small curated set of sources about an idol's early years into Postgres, then serve zh/en search through a FastAPI API and a PWA. First demo: 厉娜, about 320 documents from her own accounts (Weibo via a Baidu mirror, plus the Sina blog). Full design: `docs/DESIGN.md`. Plan: `docs/ROADMAP.md`. Sources: `docs/SOURCES.md`. Rules: `docs/ETHICS.md`.

## Layout

- `backend/src/fanchive/`: Python package (crawler adapters in `sources/`, pipeline, `search/`, `api/`, `agent/`)
- `web/`: React + Vite + TypeScript PWA
- `packs/`: YAML source packs (config only)
- `docs/`: all long-form docs
- `data/`: local only, git-ignored

## Stack

Python 3.12, uv, FastAPI, SQLAlchemy 2, Alembic, Postgres 16, httpx, OpenCC, pytest, ruff, mypy. Web: React, Vite, TypeScript, vitest. Docker Compose. GitHub Actions.

## Commands

Fill these in as they are created.

```bash
docker compose up -d db
cd backend && uv sync && uv run pytest
uv run fanchive crawl --pack ../packs/lina.yaml --source lina_blog
cd web && npm install && npm run dev
```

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
