# Proposals

Changes deliberately not made, each with the measurement that would settle it.

## Keyword search in the browser (static mode)

- **What**: in static mode (DESIGN 11.2), search `archive.json` in the browser instead of waiting for the server. 325 documents, 32 KB of text: a linear scan is instant.
- **Why not now**: it is a second search implementation next to the SQL one (DESIGN 7), and the query must be normalized exactly as `normalize()` does (OpenCC t2s, NFKC, case fold, emoji codes, DESIGN 6), which means OpenCC in the browser. Two implementations can disagree; DESIGN 13 rejected this for that reason.
- **What would settle it**: the server (Phase 2b) is still not running some weeks after the static release, and fans ask for search. Then measure: the size of an OpenCC t2s table in the bundle, and a parity test that runs the same query list through `search()` and the browser version and compares the hit ids.

## A distance cutoff for the semantic sort

- **What**: drop posts from the vector list whose cosine distance to the query is above a threshold, so `sort=semantic` stops returning 50 posts for a query the archive has nothing on (DESIGN 10.1, step 2 details).
- **Why not now**: the eval set (31 queries) only scores the top 10, and every query in it has a relevant post. A threshold picked without a measurement would drop relevant posts for short texts, which sit at odd distances (the 🐈 post, *hubness*, 3-2 results).
- **What would settle it**: add 5-10 queries with no relevant post to `eval/search.jsonl`, then print, per query, the distance of the best relevant post and of the 10th result. A threshold is worth having if one value keeps recall@10 where it is and empties most no-answer queries.

## An index for claim bigrams

- **What**: a `pg_trgm` GIN index on `text_norm` / `title_norm` (or a table of each post's bigrams) so `bigram_list()` stops running one `strpos` per piece per post (DESIGN 10.1, 3-3 live smoke run).
- **Why not now**: 325 posts; the whole statement takes a few ms, far below the LLM call's second. An index is one more thing to migrate and keep in step with `normalize()`.
- **What would settle it**: time `bigram_list()` with `EXPLAIN ANALYZE` on a 300-character claim after Phase 4 adds sources. Worth it once it passes ~50 ms, or ~5% of a verify's latency.

## Claims a fan would write, for the claim eval

- **What**: add 10-20 claims to `eval/claims.jsonl` written as a fan would say them (paraphrased, nicknames, English), not from the posts' wording.
- **Why not now**: the 91 lines were just checked by Yuhan; new lines need her review too.
- **What would settle it**: run `bigram top 6 + vector 2` against `vector only` and `bigram only` on the new lines. If the vector slots catch most paraphrases the bigrams miss, keep the split; if not, consider asking the model to rewrite the claim into search words first (one more call per verify).

## The first check on a new key, measured

- **What**: each visitor's first check sends the archive uncached: about 17,900 input tokens, **about $0.0027 by calculation** from the price table. Not measured: the eval key had the archive cached from earlier runs, and DeepSeek's cache lifetime is not documented in what we read.
- **What would settle it**: one check with a key that has never sent the archive (or after a long pause), its `cached_input_tokens` and cost from the usage line; and the same check again after 1 h and 24 h, to learn how long the cache lives. Then the About text's "about $0.003" is a measurement.
