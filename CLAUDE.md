# CLAUDE.md

Context for Claude Code and Codex working in this repo.

## Pick up here — 2026-12-06

- Written by: Claude Code. Branch `dev`; `main` holds only an empty root commit (GitHub shows it empty until the first release merge). Remote `origin` = github.com/byhAnita/fanchive, **public, and staying public** (Yuhan, 2026-12-06): never commit anything that should not be world-readable.
- Done (docs only): design review; demo scope = two of 厉娜's own accounts (`role=idol`); roadmap; branch model; MIT `LICENSE` (holder `byhAnita`); data-flow diagrams in `docs/DATAFLOW.md` (they surfaced two search rules, now in DESIGN §7: highlight position from the engine that matched, API sends segments not offsets); README in en (`README.md`) and zh (`README.zh-CN.md`), linked to each other at the top.
- Decided 2026-12-06: VPS choice is discussed at the start of Phase 2, not before. UI layout sketch is postponed until the search API works end to end (ROADMAP Phase 1).
- Verified: one GET to each demo source (SOURCES.md); `packs/lina.yaml` parses. No code exists.
- Verified 2026-12-06: all 4 Mermaid diagrams in DATAFLOW.md render with mermaid-cli 12.2.0 (installed in a temp folder, not in the repo; overview switched to top-to-bottom so it fits a phone).
- Not verified: GitHub's own Mermaid rendering (different Mermaid version); Baidu mirror date range, list endpoint, completeness of long posts.
- Next action: Phase 0 skeleton (`backend/` uv project, `docker-compose.yml`, CI), then the Baidu mirror spike in `scripts/spike/`.

## Project

Fanchive: crawl a small curated set of sources about an idol's early years into Postgres, then serve zh/en search through a FastAPI API and a PWA. First demo: 厉娜, about 320 documents from her own accounts (Weibo via a Baidu mirror, plus the Sina blog). Full design: `docs/DESIGN.md`. Data flow: `docs/DATAFLOW.md`. Plan: `docs/ROADMAP.md`. Sources: `docs/SOURCES.md`. Rules: `docs/ETHICS.md`.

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
