# Data flow

Status: v0.1 (2026-12-06), drawn before any code (ROADMAP Phase 0). The diagrams are [Mermaid](https://mermaid.js.org/); GitHub renders them. Check locally before committing a diagram change: `npx -p @mermaid-js/mermaid-cli mmdc -i docs/DATAFLOW.md -o <tmp>/DATAFLOW.md -e png` (renders every block; a syntax error fails the command). [DESIGN.md](DESIGN.md) holds the decisions; this file shows how data moves between them. Change both in the same commit.

## 1. Overview: where data lives and who moves it

```mermaid
flowchart TB
  subgraph NET["Public platforms"]
    BM["Baidu homepage<br/>Weibo mirror"]
    SB["Sina blog<br/>nana223"]
  end

  subgraph DEV["Developer machine: the only place that crawls"]
    PK["packs/lina.yaml"]
    CR["fanchive crawl<br/>adapters, rate limiter"]
    RAW[("data/raw/<br/>never edited")]
    PA["fanchive parse<br/>pure, no network"]
    NL["normalize + load"]
    DB1[("Postgres<br/>local")]
    SN["snapshot export<br/>content tables only"]
  end

  subgraph VPS["VPS, Phase 2"]
    IM["snapshot import"]
    DB2[("Postgres")]
    API["FastAPI, read-only"]
    CAD["Caddy, HTTPS"]
  end

  subgraph STATIC["Static host: pages.dev / github.io / vercel.app"]
    PWA["PWA bundle"]
  end

  PHONE["User's browser"]

  PK --> CR
  BM -- "HTTP, slow" --> CR
  SB -- "HTTP, slow" --> CR
  CR --> RAW --> PA --> NL --> DB1 --> SN
  SN -- "file copy" --> IM --> DB2 --> API --> CAD
  CAD -- "JSON, CORS" --> PHONE
  PWA -- "HTML and JS, cached" --> PHONE
```

What the picture commits us to:

- **Only the developer machine talks to the platforms.** The server never crawls and never holds a cookie.
- **Git never carries content.** The repo is public; it holds code, packs and small trimmed fixtures. `data/` is git-ignored.
- **Raw is the source of truth for parsing.** A parser fix means `fanchive parse` again over `data/raw/`, not a new crawl.
- **The server is read-only.** Its database changes only through `snapshot import`.

## 2. Crawl to database: one document's path

```mermaid
flowchart TD
  A["pack entry<br/>type, key, role"] --> B["load + validate<br/>SourceConfig"]
  B --> C["iter_raw<br/>GET, wait, checkpoint"]
  C --> D[("data/raw/platform/source_key/...<br/>bytes + url + headers + fetched_at")]
  D --> E["detect encoding<br/>header, then meta, then detection"]
  E --> F["parse<br/>list of Document"]
  F --> G["dates: Asia/Shanghai to UTC<br/>set date_precision"]
  G --> H["normalize text to text_norm<br/>same length"]
  H --> I["content_hash = sha256 of text_norm"]
  I --> J["upsert on source_key + external_id<br/>skip unchanged rows"]
  J --> K[("documents")]
```

| Stage | Input | Output | Side effects | How it is tested |
|---|---|---|---|---|
| Load pack | `packs/*.yaml` | `SourceConfig` list | none | unit test on the real `packs/` files |
| `iter_raw` | `SourceConfig`, the run's manifest | `RawItem` | network; writes `data/raw/` | fake transport and fake clock in tests; real crawls by hand |
| `parse` | `RawItem` | `list[Document]` | none (pure) | fixtures in `backend/tests/fixtures/` |
| `normalize` | `text` | `text_norm` | none (pure) | `len(text_norm) == len(text)` on every fixture |
| `load` | `Document` | row | DB write, one transaction; records the run in `crawl_runs` | integration test against Postgres |

One raw item can become **more than one document**. A mirrored Weibo post that reposts someone else's post yields the idol's own text (`role=idol`) and the reposted text (`role=unknown`, fan privacy rules, linked by `parent_id`). See DESIGN §5.3.

## 3. Search request

```mermaid
sequenceDiagram
  participant W as PWA
  participant A as FastAPI
  participant N as normalize()
  participant P as Postgres

  W->>A: GET /api/search (all=厉娜, from=2006, to=2010)
  A->>N: query terms
  N-->>A: normalized terms, same function as documents
  A->>P: filters first (date, platform, role), then match on text_norm
  Note over A,P: regex uses ~* with statement_timeout 2 s
  P-->>A: rows + first match position, from the engine that matched
  A->>A: cut snippet from text at that position
  A-->>W: results with snippet split into plain and highlighted segments
```

Two rules come out of drawing this:

1. **The engine that matched computes the position, where engines can disagree.** Regex hits use `regexp_instr(text_norm, pattern, 1, 1, 0, 'i')` (Postgres 15+): re-running a POSIX pattern through Python's `re` would disagree with Postgres on some patterns. Keyword hits are literal substrings, which `strpos()` and Python's `str.find` find at the same code point, so the API finds every occurrence in the row's `text_norm` itself (DESIGN §7.3).
2. **The API sends segments, not offsets.** Postgres counts from 1, Python from 0, and JavaScript counts UTF-16 code units, so an emoji or a rare CJK character shifts every offset after it in the browser. The API returns the snippet as `[{"text": "...", "hit": false}, {"text": "厉娜", "hit": true}, ...]` and the PWA only renders.

## 4. Fact-check agent (Phase 3)

```mermaid
sequenceDiagram
  participant W as PWA
  participant A as FastAPI
  participant P as Postgres
  participant L as LLM provider

  W->>A: POST /api/agent/verify, claim, key in a header
  A->>A: extract entities, years, terms
  A->>P: hybrid search, top-k
  P-->>A: documents
  A->>L: prompt, documents passed as data
  L-->>A: verdict, quotes, document ids
  A->>A: citation check, normalize(quote) must occur in text_norm
  A-->>W: verdict + only the citations that passed
```

The user's key passes through our server: it is used for one request and never stored or logged, but the user has to trust the server on that. The About page must say so.

## 5. Trust boundaries

| Boundary | What crosses | What must never cross |
|---|---|---|
| Platform to developer machine | HTTP responses | the developer's cookies leaving `data/cookies/` |
| Developer machine to GitHub (public) | code, packs, trimmed fixtures | `data/`, `.env`, cookies, snapshots |
| Developer machine to VPS | snapshot file: `documents`, `sources`, `aliases` | `data/raw/`, cookies, `crawl_runs` |
| VPS to browser | API response models, privacy rules applied (DESIGN §5.3) | `author_hash`, `raw_path`, `content_hash`, fan names |
| Browser to VPS | queries; in Phase 3 the user's LLM key | the key into any log or table |

The API returns **explicit response models** (a whitelist of fields), never a database row, so a new column does not leak by default.
