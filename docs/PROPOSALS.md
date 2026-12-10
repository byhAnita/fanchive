# Proposals

Changes deliberately not made, each with the measurement that would settle it.

## Keyword search in the browser (static mode)

- **What**: in static mode (DESIGN 11.2), search `archive.json` in the browser instead of waiting for the server. 325 documents, 32 KB of text: a linear scan is instant.
- **Why not now**: it is a second search implementation next to the SQL one (DESIGN 7), and the query must be normalized exactly as `normalize()` does (OpenCC t2s, NFKC, case fold, emoji codes, DESIGN 6), which means OpenCC in the browser. Two implementations can disagree; DESIGN 13 rejected this for that reason.
- **What would settle it**: the server (Phase 2b) is still not running some weeks after the static release, and fans ask for search. Then measure: the size of an OpenCC t2s table in the bundle, and a parity test that runs the same query list through `search()` and the browser version and compares the hit ids.
