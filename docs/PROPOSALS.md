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
