# Performance

What each request path costs, measured. Every number says where it came from: **measured** (a run, with its date), or **calculation**. Update a row when a change moves it; keep the old number in the history line under the table, so a regression can be seen.

## Two retrieval jobs, two techniques

- **Semantic search** (`/api/search?sort=semantic`, Phase 3-2) is retrieval only, with no LLM. It is **hybrid**: a keyword list (`strpos` on normalized text) and a vector list (e5-small embeddings in pgvector, cosine distance), merged by reciprocal rank fusion (RRF). The embedding model turns the query into a 384-number vector; posts were embedded once by `fanchive embed`.
- **Fact-check** (`/api/agent/verify`, 3-3) is **RAG**, retrieval-augmented generation: retrieve 8 posts, put them in the prompt as data, let DeepSeek write a verdict with quotes, then check every quote against its post on the server. Its retrieval differs from search: 6 slots from IDF-weighted character bigrams, then 2 from the vector list (TECH_NOTES "Claim retrieval").

So "RAG or embedding" is not a choice between the two: embedding is one retrieval technique; RAG is the pattern of retrieving and then generating. Search uses embeddings without generation; the fact-check uses embeddings (and bigrams) inside RAG.

## Search

| Path | Time per request | Memory (API container) | Quality on `eval/search.jsonl` |
| --- | --- | --- | --- |
| Keyword (`sort=oldest/newest`) | 14 ms (laptop) | 70 MiB with the model off | recall@10 0.52, nDCG@10 0.54 |
| Semantic, hybrid e5-small | 50-110 ms (laptop); live median 79 ms, max 216 ms from the laptop in Sweden, network included | 616-666 MiB steady, 1000-1070 MiB loading peak (server) | recall@10 0.89, nDCG@10 0.84 |
| Vector only (eval, not served) | — | — | recall@10 0.87 |

Inside one semantic request (laptop, measured 2026-12-11): embedding the query 16-24 ms, keyword list 10 ms, vector list 5-19 ms. Sources: DESIGN 10.1 "3-2 results", "Step 2 results", "Step 4 action 4 results".

## Fact-check (RAG)

Measured 2026-12-12, local `fanchive serve` on the dev database, real DeepSeek `deepseek-flash`, thinking off, 20 dev claims plus one claim repeated 6 times (scratch script; numbers from the response's `usage`):

| Part | Median | Range | Share of the total |
| --- | --- | --- | --- |
| Retrieval on our server (embed claim + bigram SQL + vector SQL + rows) | 39 ms | 22-336 ms (the slow ones are the first calls after start) | ~4% |
| DeepSeek call | 999 ms | 715-1505 ms | ~93% |
| Whole verify on our server | 1069 ms | 824-1549 ms | |

| Tokens per call | Value |
| --- | --- |
| Input | 699-1801, median about 1000 (system rules ~290 tokens, the rest is the claim and 8 posts) |
| Output | 55-119, median about 70 |
| Cached input, a claim seen for the first time | 128-256 tokens, 12-14% of the input (smoke runs, 60 calls) |
| Cached input, the same prompt sent again (minutes to hours later) | 72-82% of the input; the hit stops short of the whole prompt |

**Prefix cache (KV cache), what the numbers say:**
- DeepSeek caches a prompt prefix in blocks: every hit seen is a multiple of 128 tokens.
- Only what is identical from the first byte can hit. Our prompt is static rules first, then the claim and posts, so a new claim can hit only the rules. Retrieved posts differ per claim, so most of the prompt is always a miss. That is the nature of RAG, not a layout mistake.
- It saves money, not time here: a cached call cost about $0.00007 against $0.00017-0.0003 for a first-seen claim (off-peak), but latency medians were the same within noise (935 ms repeated vs 999 ms distinct). Output generation and the round trip dominate at ~1000 input tokens.
- **Unverified**: how long DeepSeek keeps a prefix; one claim repeated hours after the smoke run hit only 128 tokens, others hit 72-82%.

Cost per check: $0.00007-0.0003 (**measured**, off-peak); peak hours double it (the price table, **calculation**). Accuracy: dev split 20/20, test split 33/40 (DESIGN 10.1 "3-3 live smoke run").

## What each call records

Every verify returns, and `fanchive serve` logs one line with: provider, requested and reported model, `system_fingerprint` (the provider's build id), `finish_reason`, input / cached / output tokens, LLM latency, retrieval time, total time, estimated cost (`—` when unknown), verdict, quotes kept and dropped, attempts. Never the claim or the key.

*(2026-12-12)* Until this date the log line was written but never printed: `fanchive serve` left the `fanchive.*` loggers without a handler (uvicorn configures only its own), and the tests read records through pytest's `caplog`, which adds its own handler. Fixed; a test now runs `serve` and reads stderr.

## Next measurements (proposed, not done)

1. **Thinking on vs off** on the dev split, 3-5: accuracy, latency, output tokens and cost side by side. The biggest open trade-off in the agent.
2. **Tail latency, not only medians**: p95 of the live API from the server's own log lines (a script that parses `docker compose logs`; no metrics table, so no claim text is ever stored).
3. **Concurrency**: four agent slots and the search thread pool under a small load test on the server, to see whether a slow LLM call ever delays a search.
4. **Warm-up**: the first verify or semantic search after a start is 5-8x slower in retrieval (189-336 ms vs 39 ms); one warm-up query at startup would hide it. Worth it only if starts are frequent.

## Fact-check eval runs (2026-12-13)

From `fanchive eval claims` (in process, no HTTP; `docs/EVAL.md`), deepseek-flash, thinking off. Retrieve-8, claim first (shipped): LLM latency median 674-737 ms, p90 804-951 ms; input cached 32% on a first pass over the test split, 83% when the same prompts repeat. Whole archive (325 posts, about 17,900 input tokens a call), documents first: median 967-1011 ms, p90 1097-1331 ms, 94-99% cached. Same archive, claim first: median 945 ms, 1.5% cached. Thinking on: median 1111 ms, p90 2071 ms. deepseek-v4-pro: median 1540 ms.

Since 3-6 the whole archive, documents first, is the shipped path (retrieve-8 is the fallback). Runs I and J on it: LLM latency median 866-891 ms, p90 994-1047 ms; 98.8% of input cached (key already warm); about $0.00014 a check (estimate). `retrieval_ms` now covers loading all posts (one `SELECT` of 325 rows) instead of the bigram and vector lists: **not measured** separately yet; read it from the `agent verify` log line after the next live check.
