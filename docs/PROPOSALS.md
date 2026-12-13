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

## Closed-world contradictions: which reading should the set reward? (labelling rule: Yuhan's call, reopened)

- **What**: in 3-6 c31 "2009年厉娜帮五月天拍了MV" and c34 "厉娜2025年去英国是在夏天" were relabelled `not_enough_evidence` (Yuhan's OK to the 3-5 recommendation): one MV for 青蛙合唱团 does not rule out one for 五月天, and a winter trip does not rule out a summer one, which is the prompt's rule ("cannot be true together").
- **New evidence (EVAL.md, run J)**: with the whole archive the model answers `contradicted` on these two in 5 of 6 answers, with reasons a fan would accept ("the 2009-07-09 blog says the MV was for 青蛙合唱团, not 五月天"). It reads "the MV" and "the trip" as the one the posts describe. Under the new labels the test split scores 94.2%, under the old 97.5%, with the same answers.
- **What would settle it**: Yuhan picks the reading a fan wants. (a) Keep the new labels and tighten nothing (the model's answers count as misses); (b) go back to the old labels, since a fan asking about "the" trip means the one in the posts; (c) keep the labels and add one prompt line on definite claims ("the trip", "the MV") so the model says which post it read them as, measured on dev first. I lean (b): the reasons are right for the reader, and the rule would be changed to match, in one prompt line measured on dev.

## English dev claims: drafts waiting for Yuhan's check

- **What**: 10 English dev claims (c61-c70) in `eval/claims-draft.jsonl`, `checked: false`, drafted from posts no other claim uses; `eval claims` does not load that file. Retrieve-8 finds a gold post for 2 of their 8 gold-bearing claims (indicative: the labels are unchecked).
- **Why it still matters with the whole archive**: dev has 1 English claim of 20, so nothing English is measured on dev; and retrieval is still the fallback past the size guard (DESIGN 10.1, 3-6), where English claims fail.
- **What would settle it**: Yuhan checks the ten; they move into `claims.jsonl`; then one dev run with the shipped path, and `--context retrieved --no-llm` (free) with and without the rule "a claim with no CJK character gets all 8 slots from the vector list".

## The first check on a new key, measured

- **What**: each visitor's first check sends the archive uncached: about 17,900 input tokens, **about $0.0027 by calculation** from the price table. Not measured: the eval key had the archive cached from earlier runs, and DeepSeek's cache lifetime is not documented in what we read.
- **What would settle it**: one check with a key that has never sent the archive (or after a long pause), its `cached_input_tokens` and cost from the usage line; and the same check again after 1 h and 24 h, to learn how long the cache lives. Then the About text's "about $0.003" is a measurement.
