**English** | [简体中文](README.zh-CN.md)

# Fanchive

Search an idol's early public posts, gathered from several sources, from your phone. Fans call digging up this early content *考古* ("archaeology"); platform search is weak for it.

> **Status: pre-alpha.** Design docs only; no code yet. Phase 0 (setup and source spike) starts December 2026. See the [roadmap](docs/ROADMAP.md).

## What it will do

- Collect text from a small, named set of public sources, listed in a YAML **source pack** per idol.
- Search by keywords (AND / OR / NOT) or regex, and filter by year, source, and who posted it: the idol herself, official accounts, fan clubs, media or fans.
- Match traditional and simplified Chinese against each other, and expand an idol's aliases (real name, nicknames, English name).
- Serve a zh / en web app (PWA) that works on a phone.
- Later: semantic search, and a fact-check agent that answers only from the archive with checked citations, using your own LLM API key.

## First demo

厉娜 (Li Na, *Super Girl* 2006). About 320 documents, all from her own accounts:

- her Weibo posts, as mirrored on her Baidu homepage (~273 items);
- her Sina blog (~51 posts).

The counts come from a single check on 2026-12-06 ([SOURCES.md](docs/SOURCES.md)).

## How it works

Crawl on a local machine, keep every raw response, parse and normalize into Postgres, then copy a snapshot to a small server that serves read-only search to the PWA. Diagrams: [DATAFLOW.md](docs/DATAFLOW.md).

Fans of another idol can write their own source pack, run the crawler locally and deploy their own instance.

Planned stack: Python 3.12, FastAPI, Postgres, React + Vite + TypeScript, Docker Compose, GitHub Actions.

## Docs

| Doc | Contents |
|---|---|
| [DESIGN.md](docs/DESIGN.md) | architecture, data model, search, agent |
| [DATAFLOW.md](docs/DATAFLOW.md) | how data moves, trust boundaries |
| [ROADMAP.md](docs/ROADMAP.md) | phases and milestones |
| [SOURCES.md](docs/SOURCES.md) | per-source notes and probe results |
| [ETHICS.md](docs/ETHICS.md) | crawling and publishing rules |
| [TECH_NOTES.md](docs/TECH_NOTES.md) | why each technique beat the simple option |
| [CONTRIBUTING.md](CONTRIBUTING.md) | branches, commits, checks |

## Ethics

Fanchive crawls only named public accounts, slowly, without bypassing logins or captchas. It stores links to images and video, not the files. This repository holds code and configuration only, never crawled content. A takedown contact will be on the app's About page once it is deployed. Details: [ETHICS.md](docs/ETHICS.md).

Fanchive is a fan project. It is not affiliated with 厉娜, her management, Weibo, Baidu or Sina.

## License

Code: [MIT](LICENSE). Crawled content is not part of this repository and belongs to its original authors.
