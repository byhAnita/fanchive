**English** | [简体中文](README.zh-CN.md)

# Fanchive

Read an idol's public posts in time order, and search them, from your phone. Fans call digging up early posts *考古* ("archaeology"), and platform search is weak at it. Fanchive gathers the posts from several sources into one archive.

> **Status: v0.6.0.** The app is online with search: every post, by year and in order, search by meaning, keyword or regex, answered by a small server, and a fact-check of a sentence against the posts with your own DeepSeek key. See the [roadmap](docs/ROADMAP.md).

## Open the app

**https://byhanita.github.io/fanchive/**: online since 2026-12-10; search since 2026-12-11 (v0.3.0); search by meaning since 2026-12-12 (v0.4.0); fact-check since 2026-12-13 (v0.5.0; reads the whole archive since v0.6.0). Search allows 30 searches at once per visitor, then 30 a minute.

Quick guide:

- **Read in order**: tap a year, or **Read from the start**; **Earlier** / **Later** on every post.
- **Search** (local run, or from v0.3.0): type in the box; **Filters** for more options.
- **Check a sentence** (from v0.5.0): the card on the home page; needs your own DeepSeek API key.
- **Install**: Safari → Share → **Add to Home Screen**.

Full steps: [How to use the app](#how-to-use-the-app).

## The first archive: 厉娜

厉娜 (Li Na, *Super Girl* 2006): 325 posts, all from her own accounts.

- Her Sina blog: 51 posts, 2007 to 2010.
- Her Weibo posts, from the mirror on her Baidu homepage: 274 posts, 2018 to 2026. The mirror holds nothing older, so 2010 to 2018 is a gap for now.

Counts are from the crawl on 2026-12-07 ([SOURCES.md](docs/SOURCES.md)).

## Features

- **Read in order.** A year strip shows how many posts each year has. Tap a year, or start from the very first post with **Read from the start**. Every post has **Earlier** / **Later** links.
- **Search by meaning.** The search box ranks posts by how close they are to what you typed, so a paraphrase or an English query finds posts that share no word with it (the 50 closest; a small multilingual model on the server, combined with keyword matches). Switch to **Oldest first** or **Newest first** for exact word matches.
- **Search.** Search for words in titles and text. Under **Filters** you can also match any of several words, exclude words, use a regular expression, pick a year range and sources, and choose the oldest or newest first. Matches are marked in the results.
- **Check a sentence.** Type something said about her; a language model reads every post and says whether they support it, say otherwise, or settle nothing, quoting the posts by date. Quotes are checked word for word on the server. It uses your own DeepSeek API key, sent with each check and never stored by the server; the app keeps it only in the open tab unless you ask it to remember it.
- **Traditional and simplified Chinese match each other.** So do full-width and half-width characters, and upper and lower case.
- **Every post links to its original**, and to an archived copy where one exists. Photos and videos stay on the original site: the app shows how many there are and links to them.
- **Phone first.** Installable as an app (PWA) that opens offline, though searching needs a connection. Chinese or English interface, light or dark, standard or larger text.
- **About page.** A profile with a source for every fact, each source with its post count per year, the privacy rules and how to ask for a post to be removed.
- **One config file per idol.** The idol, her sources, colours and profile live in a YAML **source pack** ([packs/lina.yaml](packs/lina.yaml)). Fans of another idol can write their own pack and run their own instance.

## How to use the app

1. On the home page, tap a year in **Browse by year**, or **Read from the start**.
2. Or type in the search box. **Filters** opens advanced search; **Apply** runs it.
3. Tap a result to read the whole post. **Earlier** and **Later** move through time; **Open the original** goes to the source site.
4. To check a sentence, tap **Check a sentence** on the home page. Type the sentence and tap **Check**. Without a key, the **Model and key** panel opens, with a short guide to getting a DeepSeek key.
5. The buttons at the top right switch light/dark, text size and language, and open **About**.
6. To install it on an iPhone, open it in Safari, tap Share, then **Add to Home Screen**. The installed app is called Fanchive.

Search links can be shared: the query, filters and page are all in the URL.

## Run it locally

You need Docker, [uv](https://docs.astral.sh/uv/) and Node 24. The commands are for a bash shell, run from the repository root.

```bash
cp .env.example .env                  # then set POSTGRES_PASSWORD (the database URLs reuse it)
docker compose up -d --wait db        # Postgres 16 on 127.0.0.1:5432
set -a && . ./.env && set +a          # load the settings into the shell

cd backend && uv sync
uv run alembic upgrade head           # create the tables
# Crawling calls the live sites, slowly (3 s between requests). Read docs/ETHICS.md first.
uv run fanchive crawl --pack ../packs/lina.yaml --source lina_blog --data-dir ../data          # about 3 min
uv run fanchive crawl --pack ../packs/lina.yaml --source lina_weibo_baidu --data-dir ../data   # about 2 min
uv run fanchive load  --pack ../packs/lina.yaml --source lina_blog --data-dir ../data
uv run fanchive load  --pack ../packs/lina.yaml --source lina_weibo_baidu --data-dir ../data
uv run fanchive serve                 # API on http://127.0.0.1:8000, docs at /api/docs
```

In a second terminal:

```bash
cd web && npm ci && npm run build && npm run preview   # app on http://localhost:4173
```

`npm run dev` gives a dev server on port 5173 instead. Both send `/api` to `fanchive serve`. Tests and the other commands are in [CONTRIBUTING.md](CONTRIBUTING.md) and [CLAUDE.md](CLAUDE.md).

## How it works

The crawler runs on a local machine. It saves every raw response, then parses and normalizes the posts into Postgres. A FastAPI server answers search and reading requests, and a React PWA calls it. Later, a snapshot of the database goes to a small server for read-only public use. Diagrams: [DATAFLOW.md](docs/DATAFLOW.md).

## Tech stack

| Part | Tools |
|---|---|
| Crawler and pipeline | Python 3.12, httpx, Beautiful Soup + lxml, pydantic, OpenCC (traditional to simplified) |
| Database | PostgreSQL 16, SQLAlchemy 2, Alembic migrations |
| API | FastAPI, uvicorn; OpenAPI schema, from which the web app's types are generated |
| Web app | React 19, React Router, TypeScript, Vite, vite-plugin-pwa (Workbox); CSS modules, no UI framework |
| Quality | pytest + Hypothesis, ruff, mypy (strict); vitest + Testing Library, ESLint; every new test is checked against a deliberately broken version of the code |
| Infrastructure | Docker Compose, GitHub Actions (CI runs the tests against a Postgres service container) |

Why each technique beat the simple option: [TECH_NOTES.md](docs/TECH_NOTES.md).

## Docs

| Doc | Contents |
|---|---|
| [DESIGN.md](docs/DESIGN.md) | architecture, data model, search, API, web app |
| [DATAFLOW.md](docs/DATAFLOW.md) | how data moves, trust boundaries |
| [ROADMAP.md](docs/ROADMAP.md) | phases and milestones |
| [SOURCES.md](docs/SOURCES.md) | per-source notes and probe results |
| [ETHICS.md](docs/ETHICS.md) | crawling and publishing rules |
| [TECH_NOTES.md](docs/TECH_NOTES.md) | why each technique beat the simple option |
| [EVAL.md](docs/EVAL.md) | how well the fact-check works: accuracy, citations, cost, the misses |
| [CHANGELOG.md](CHANGELOG.md) | what each release contains |
| [CONTRIBUTING.md](CONTRIBUTING.md) | branches, commits, checks |

## Coming next

- Phase 2: public hosting (the app on GitHub Pages, the API on a small server). The deploy workflow and the release script are ready ([DESIGN §11](docs/DESIGN.md#11-deployment)).
- Phase 3: the fact-check evaluation is written up in [EVAL.md](docs/EVAL.md) (held-out sentences: about 99% right since v0.6.0, which gives the model the whole archive; 83% in v0.5.0, which gave it the 8 closest posts); more LLM providers later.
- Phase 4: more sources, starting with her Weibo account directly, to fill the 2010 to 2018 gap.

## Ethics

Fanchive crawls only named public accounts, slowly, without bypassing logins or captchas. It stores links to images and video, not the files. This repository holds code and configuration only, never crawled content. The app's About page says how to ask for a post to be removed. Details: [ETHICS.md](docs/ETHICS.md).

Fanchive is a fan project. It is not affiliated with 厉娜, her management, Weibo, Baidu or Sina.

## License

Code: [MIT](LICENSE). Crawled content is not part of this repository and belongs to its original authors.
