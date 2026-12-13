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

## The whole archive in the fact-check prompt, documents first (big change: Yuhan's call)

- **What**: `POST /api/agent/verify` gives the model every post (325, oldest first) instead of the 8 that retrieval picks, with the documents *before* the claim so they are one fixed prefix the provider caches. Retrieval would stay for search, not for checks. The eval already has both (`--context all --layout docs-first`).
- **Measured (3-5, `docs/EVAL.md`)**: test split, deepseek-flash, three runs each: whole archive docs-first **39, 39, 38 / 40** (mean 96.7%) against retrieve-8 **35, 31, 34 / 40** and, on a clean commit, **33, 33, 33 / 40** (six runs, mean 83.0%). Cost per 40 claims $0.0054 (94-99% of input tokens cached) against $0.0032-0.0066; LLM latency median about 0.98 s against 0.70 s. The same layout with the claim first: cache 1.5%, $0.108 per 40 claims. Retrieval misses (3 of 26 gold-bearing test claims, all English) disappear, because there is nothing to miss.
- **Why not now**: it is a change to the shipped design (DESIGN 10: "retrieval top 8"), the prompt and its golden file, and what the page shows ("the posts the model was given" would be all of them). And it has limits that the eval does not show:
  - DeepSeek's cache is per account. Every visitor uses their own key, so each visitor's first check is uncached: about 18,000 input tokens, $0.0027 by the price table (calculation), then about $0.00013 a check while the cache lives. The cache lifetime is not documented in what we read (**unverified**).
  - Size: 18k tokens for 325 posts. Phase 4 sources (her 2010-2018 Weibo) could multiply that; the context limit and the first-call cost grow with it. Past a few thousand posts this stops working and retrieval comes back.
  - Every check sends the whole archive to DeepSeek. The archive is public already, so no new privacy exposure, but it is a larger request on the visitor's key.
- **What would settle it**: Yuhan's decision on the trade (accuracy +13 points against a first-check cost of about $0.003 and a design that stops scaling past a few thousand posts). If yes: a design entry, a `context` setting on the server (`retrieved` / `all`, default decided by her), the prompt order change with its golden diff read, the page's "posts given" list changed to the quoted posts only, then one dev run and one test run of three. The middle path "retrieve more" was measured (EVAL.md run H): top 30 raises recall to 25/26 but accuracy stays at 82.5%, so the gain comes from the posts a claim leans on besides its gold post, not from rank.

## Closed-world contradictions in the claim labels (labelling rule: Yuhan's call)

- **What**: some `contradicted` labels assume the posts list everything: c31 "2009年厉娜帮五月天拍了MV" (the post says she shot an MV for 青蛙合唱团) and c34 "厉娜2025年去英国是在夏天" (a post shows her in Cambridge in winter; a winter trip does not rule out a summer one). Not c33 "went to Bangkok alone": its post says 和好朋友一起, a real contradiction (missed by retrieval, not by judgement). The prompt defines contradicted as "cannot be true together with the claim", and an MV for one band does not rule out one for another. The model answering `not_enough_evidence` on these follows our own rule; in the retrieve-8 runs, c31 and c34 are 2 of the 5-6 contradicted misses.
- **What would settle it**: Yuhan picks one rule for the set: (a) relabel such claims `not_enough_evidence` with the reason in `note`, or (b) keep them and change the prompt's definition to allow "the posts describe it differently" (then measure on dev first: a looser rule may turn true `not_enough_evidence` answers into wrong `contradicted` ones). Either way the claim file changes need her check.

## Gold posts for claims about "never" (label gap)

- **What**: c26 "厉娜从来没有拍过MV。" (dev) lists two gold posts; the model also quoted 2009-07-09 "明天要帮青蛙合唱团拍MV" and a later post about the 青蛙乐队 MV costume, both of which contradict the claim just as well. Counted against citation precision now (2 of the 15 kept quotes in dev run 1).
- **What would settle it**: Yuhan adds the two posts (`sina_blog:1282376182/4c6f81f60100e3y9`, `sina_blog:1282376182/4c6f81f60100ef3i`) to c26's gold, or says gold lists are examples, not complete; then citation precision for a "never" claim needs a different count.

## English claims in the dev split (eval gap)

- **What**: dev has 1 English claim of 20 (c44, no gold post); test has 8 of 40. All three retrieval misses in the test split are English (c09, c14, c33): the bigram list matches Latin words as substrings ("in", "she", "to") and its 6 slots push the vector list's right post out (c33: gold post 5th on the vector list, not in the blend). A fix, "a claim with no CJK character gets all 8 slots from the vector list", cannot be measured on dev, and choosing it from test misses would be tuning on the test split. The search set's English queries are short phrases and do not separate the two (8/13 each).
- **What would settle it**: 8-10 English dev claims, drafted from the posts and checked by Yuhan, then `eval claims --split dev --no-llm` (free) with and without the rule. Moot if the whole-archive proposal above is taken.

## Repair or retry a reply that is almost JSON

- **What**: 2 of 520 eval calls (3-5) failed as `bad_model_output`. One kept raw reply (c54) is a correct answer with `，` (full-width comma) between two keys. Today the route answers 502 and the reader pays again by hand. Options: (a) retry once, as for a blank reply (one more paid call, only on failure); (b) before giving up, replace `，` / `：` used as JSON separators (between `]`, `}` or `"` and the next `"`) and parse again.
- **Why not now**: DESIGN 3-3 chose "a malformed reply is not retried" on purpose (a test pins it), and (b) can change the reason's text when it quotes punctuation. About 1 in 260 calls.
- **What would settle it**: the raw replies of more failures (the eval now keeps them). If they are mostly separator slips, (b) with a test on quoted punctuation; if they vary, (a).
