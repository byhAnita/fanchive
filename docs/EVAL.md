# Fact-check evaluation (Phase 3, items 3-5 to 3-7)

How well the fact-check (核实一句话, `POST /api/agent/verify`) judges a sentence against the archive, what it costs, and where it fails. Numbers only, no pass/fail. Design: DESIGN 10.1 "3-5 details"; command: `fanchive eval claims`.

**Read this first: the test split is not a blind estimate.** I (Claude) looked at test-split claims while diagnosing retrieval in 3-3 (DESIGN 10.1, "3-3 live smoke run"), and the 6/2 bigram/vector split in retrieval was chosen with those misses in view. The test numbers below are an honest measurement of the shipped system on 40 held-out-by-label claims, but they are optimistic by an unknown amount. Nothing in this document was tuned on the test split after that.

## The set

- `eval/claims.jsonl`: 60 claims, 20 per label (`supported`, `contradicted`, `not_enough_evidence`); dev 20 (7/7/6), test 40 (13/13/14). In 3-6 c31 and c34 were relabelled (20/18/22, run J); in 3-7 they went back, and ten English dev claims (c61-c70) were added: now 70 claims, 25/23/22, dev 30 (12/10/8), test 40 (13/13/14). Each claim names its gold posts (the posts that settle it) by stable key.
- Drafted by Claude from the posts only (DESIGN 10.1, "3-1 details"), every line checked by Yuhan (91 lines across both eval sets, 87 right as drafted). Four claims she knows to be false in the world stay `not_enough_evidence`, because no post says so: the fact-check judges the archive, not the world.
- Languages: dev 19 Chinese + 11 English (since 3-7); test 32 Chinese + 8 English. c61-c70 were checked by Claude against the post text and moved in on Yuhan's OK without her reading each line (their `note` says so).
- Written from the posts' own wording, which flatters word-overlap retrieval. A fan's paraphrase is not in the set (PROPOSALS, "Claims a fan would write").

## How a run works

`fanchive eval claims --dir ../eval --split dev|test --data-dir ../data [--model M] [--context retrieved|all] [--layout claim-first|docs-first] [--thinking off|on] [--repeat N]` runs each claim through `verify()` in process (the function the route calls, same e5-small encoder, the dev database with all 325 posts), with Yuhan's DeepSeek key from the shell. Every answer is stored in full under `data/eval-runs/` (not committed: it holds model output), and the report is computed from that file, so `--report PATH` reprints it without a call.

Metrics:

- **accuracy**: verdict equals the label; per label and as a confusion table.
- **citation precision**: of the quotes that passed the server's check, the share from a gold post, over `supported` and `contradicted` claims. Gold lists name the posts that settle a claim, not every post that could; a quote from another relevant post counts against this (one such case found, c26, below).
- **dropped quotes / downgrades**: quotes the server's citation check removed, and verdicts lowered to `not_enough_evidence` because no quote survived.
- **D-label reasons**: reasons that mention the prompt's internal refs (D1, D2, ...), which readers never see. Should be 0.
- **wrong-language reasons**: reasons not in the claim's language (CJK share above 20% = Chinese).
- **retrieval recall@8**: claims with at least one gold post among the 8 posts the model was given (only claims with gold posts: 26 in test, 14 in dev).
- **tokens, LLM latency (median, p90), cost**: cost is our estimate from DeepSeek's price table (read 2026-12-12), not the bill.

DeepSeek is called at its default temperature, so one run is one sample; the reported runs are repeated three times.

## Results

All runs 2026-12-13, `deepseek-flash` unless named, thinking off unless named. Commit per run in its file; runs A and B were on `82cefef` with the eval code not yet committed (the same code as `bbf6f4b`), so they were repeated on `aec67b0` (A2, B2).

| Run | Split | Setup | Accuracy | Recall@8 | Cost (est.) | LLM latency median / p90 |
|---|---|---|---|---|---|---|
| A | dev | shipped (retrieve 8, claim first) | 20/20 | 14/14 | $0.0015 | 693 / 874 ms |
| A2 | dev | shipped, clean commit | 20/20 | 14/14 | $0.0016 | 720 / 951 ms |
| B | test | shipped, 3 runs | 35, 31, 34 / 40 (mean 83.3%) | 23/26 | $0.0130 | 674-709 / 870-893 ms |
| B2 | test | shipped, 3 runs, clean commit | 33, 33, 33 / 40 (mean 82.5%) | 23/26 | $0.0095 | 684-737 / 804-882 ms |
| C | test | whole archive, claim first | 37/40 | n/a | $0.1078 | 945 / 1206 ms |
| D | dev | shipped, **thinking on** (max_tokens 8000) | 20/20 | 14/14 | $0.0059 | 1111 / 2071 ms |
| E | test | shipped, **deepseek-v4-pro** | 31/40 | 23/26 | $0.0284 | 1540 / 1825 ms |
| F | dev | whole archive, **documents first** | 20/20 | n/a | $0.0052 | 1011 / 1331 ms |
| G | test | whole archive, documents first, 3 runs | 39, 39, 38 / 40 (mean 96.7%) | n/a | $0.0162 | 967-987 / 1097-1262 ms |
| H | test | retrieve **30**, claim first, 3 runs | 34, 33, 32 / 40 (mean 82.5%) | 25/26 (at 30) | $0.0175 | 731-749 / 837-886 ms |

Every run: 0 reasons with a D-label except one in E (c60, v4-pro); 0 reasons in the wrong language; 0 quotes dropped except 2 in A, 1 in A2 and 2 in D (all dev); 0 downgrades; 2 failed calls in 520: G run 1, c20 (a reply with no valid verdict; the raw reply was not kept then) and B2 run 3, c54 (raw reply kept: valid content, but a full-width comma "，" between two JSON keys, so not JSON; the verdict inside was right).

Cache, from the token counts: shipped prompt 32% of input cached on a first pass over the test split, 83% when the same prompts repeat (runs 2 and 3 of B); whole archive claim first 1.5%; whole archive documents first 94-99%.

### The shipped system on the test split (B, B2)

Six runs: 35, 31, 34, 33, 33, 33 of 40, mean 83.0%. Per label in B: `supported` 10, 8, 9 of 13; `contradicted` 11, 10, 11 of 13; `not_enough_evidence` 14, 13, 14 of 14. Almost every miss is a verdict of `not_enough_evidence` on a claim the posts do settle: the system errs on the side of saying nothing, which is the safe direction for this feature.

The misses, read one by one (B and B2):

- **Retrieval missed the gold post (c09, c14, c33; every run).** All three are English claims. The bigram list matches Latin words as substrings ("in", "she", "to") and its 6 slots push the vector list's right post out; for c33 the gold post is 5th on the vector list and not among the 8 given. The model then answered correctly from what it was given ("none of the posts mention a trip to Bangkok").
- **Labels that assume the posts list everything (c31; c34 in one run).** c31 "2009年厉娜帮五月天拍了MV" is labelled `contradicted` because the post says the MV was for 青蛙合唱团; the prompt defines contradicted as "cannot be true together", and one MV does not rule out another. The model's `not_enough_evidence` follows our rule. A labelling question for Yuhan; settled in 3-7 (below).
- **Needs two posts (c20; every run).** "2026年6月13日厉娜在北京有一场活动" is settled by "613" in one post and "倒计时18天 北京见" in another; the model found only the first among the 8.
- **Unstable (c13, c16, c28, c34, c49 changed verdict between runs).** c13 and c16 sit on an inference the posts leave implicit (豆豆 is a dog only by an emoji in one post). c49 "首张专辑的名字叫《广州爱情故事》" once became `supported`: the post says the song is the album's lead single, and the model stepped from there to the album's name.

### Thinking (D)

Same 20/20 on dev, 4x the cost, p90 latency more than doubled. The dev split is already at 20/20 with thinking off, so it cannot show a gain: the run shows only the price. Not worth switching on without a harder dev set.

### A bigger model (E)

`deepseek-v4-pro` scored 31/40 against flash's 31-35, at 6.5x the cost and 2x the latency. It fails in a new direction: four `not_enough_evidence` claims became `supported` by over-inference (a hashtag #0222 read as her birthday; attending an award ceremony read as winning an award; two posts three weeks apart joined into one fact). It also put "D3" and "D5" in a reason, the only D-label leak in all runs. Flash stays.

### The whole archive instead of retrieval (C, F, G)

With all 325 posts (about 18,000 tokens) the model is right more often: 96.7% over three test runs against 83.3% for retrieve-8. The three English retrieval misses disappear (there is nothing to miss), and c20 is found, since both of its posts are present. The remaining misses: c49 (the album name, `contradicted` in two runs), c28 (one run), and one unreadable reply.

The order of the prompt decides the price. With the claim first, as shipped, the prefix changes on every call and 1.5% is cached: $0.108 per 40 claims. With the documents first, the archive is the same prefix on every call and 94-99% is cached: $0.0054 per 40 claims, close to retrieve-8's $0.0032-0.0066. Latency rises from about 0.7 s to about 1.0 s.

**Is it just more posts? No (run H).** Retrieving 30 posts instead of 8 lifts recall from 23/26 to 25/26 (also 25/26 at 50, measured free with `--no-llm`) but not accuracy: 82.5% over three runs, the same as top 8. c33's post is now among the 30 and c33 is answered right; but c09's post is still not found, c14 (three posts needed) gets two, c20 (two needed) gets one, and c16 has its gold post among the 30 yet stays `not_enough_evidence` in all three runs, while with the whole archive (several posts mention 豆豆) it is right. What the whole archive adds is the *other* posts a claim leans on, not a better rank for the one gold post. So a bigger top-k is not a cheaper middle path.

This was not shipped in 3-5 (it is the default since 3-6, below). It changes the design (retrieval out of the fact-check path, the prompt order, what the page lists), and it has costs this eval cannot see: DeepSeek caches per account, and every visitor uses their own key, so each visitor's first check pays for the whole archive uncached (about $0.0027, calculated); and it only works while the archive fits comfortably in the context window. Written up for Yuhan's decision in PROPOSALS, "The whole archive in the fact-check prompt".

## 3-6: the whole archive as the default (I, J)

Yuhan approved the 3-5 proposals on 2026-12-13 (DESIGN 10.1, "3-6 details"): the fact-check now gives the model every post, documents first (retrieval only past a size guard, or with `AGENT_CONTEXT=retrieved`); an unreadable reply is retried once; c31 and c34 were relabelled `not_enough_evidence` and c26 got two more gold posts. Runs on commit `3e5a9d0`, the shipped path with no flags (`--context all`, layout docs-first):

| Run | Split | Setup | Accuracy | Cost (est.) | LLM latency median / p90 |
|---|---|---|---|---|---|
| I | dev | shipped (3-6) | 20/20; citation precision 17/17 | $0.0027 | 866 / 994 ms |
| J | test | shipped (3-6), 3 runs | 38, 36, 39 / 40 (mean 94.2%) with the new labels; 40, 38, 39 (97.5%) with the 3-5 labels | $0.0167 | 881-891 / 1009-1047 ms |

- **The relabel and the model disagree.** With the whole archive the model calls c31 and c34 `contradicted` in 5 of 6 answers, with reasons a fan would accept: "the 2009-07-09 blog says the MV was for 青蛙合唱团, not 五月天"; "the 2025-02-07 post says 剑桥的冬天, so the trip was in winter". It reads "the MV" and "the trip" as the one the posts describe; the prompt's rule ("cannot be true together") says otherwise. With retrieve-8 it had answered `not_enough_evidence` on c31 every time and on c34 once. So the label change cost these runs 5 points without the model changing; which reading the set should reward went back to Yuhan; settled in 3-7 (below).
- **The other misses**: c17 and c28 once each became `not_enough_evidence` (run 2).
- **The retry worked once**: run 3 made 41 calls for 40 claims; c20's first reply was unreadable and the second was right. 0 failed claims in 120.
- **First check on a key**: the dev run's first claim was already 99% cached (17,664 of 17,873 input tokens), because this key had sent the same archive minutes before. The uncached first check (about $0.0027) is still a calculation, not a measurement.
- **English drafts** (c61-c70, then unchecked drafts; in `claims.jsonl` since 3-7): retrieve-8 finds a gold post for 2 of the 8 claims that have one, the same weakness as in the test split. Nothing to retrieve with the whole archive.

## 3-7: the closed-world reading in the prompt (K, L)

Yuhan chose option (b) on 2026-12-13 (DESIGN 10.1, "3-7 details"): c31 and c34 back to `contradicted`, and one prompt line under `contradicted` saying that a claim about one event is about the event the documents describe, so another date, season, place or person contradicts it. c26's two MV posts moved from gold to near (they are gold for c31, and no post may be gold in both splits). c61-c70 joined dev. Shipped path, no flags:

| Run | Split | Setup | Accuracy | Cost (est.) | LLM latency median / p90 |
|---|---|---|---|---|---|
| K | dev (30) | 3-7 prompt | 29/30; citation precision 26/28 | $0.0069 | 927 / 1027 ms |
| L | test | 3-7 prompt, 3 runs | 39, 40, 40 / 40 (mean 99.2%) | $0.0170 | 842-888 / 996-1011 ms |

- **Against run J under the same labels** (97.5%): 99.2%. c31 and c34 right in all three runs.
- **The new line reached too far once**: c49 ("首张专辑的名字叫《广州爱情故事》", not enough evidence) was answered `contradicted` in run 1 ("the post only says it is the lead song, which shows the claim is not true"), right in runs 2 and 3. Watch it; one in three is not enough to change the line.
- **c69 (Spotify) held**: the post lists three platforms; the model answered `not_enough_evidence`, so the line did not turn "a list without X" into a contradiction.
- **The dev miss, c06**, is a quoting slip: the right verdict, but the quote was not word for word, so the server dropped it and the verdict fell to `not_enough_evidence` (the downgrade rule, 3-3). It passed in run I.
- **English dev claims**: 10 of 10 right (5 supported, 3 contradicted, 2 not enough evidence).

## Found on the way

- **A gold list is not every relevant post (c26, dev).** "厉娜从来没有拍过MV" lists two gold posts; the model also quoted two other posts about the 青蛙合唱团 MV, which contradict the claim just as well. Citation precision counted them as wrong. PROPOSALS, "Gold posts for claims about never".
- **An unreadable reply was lost.** The failed call in G kept only the error message, not what the model wrote. `AgentFailure` now carries the raw reply for the eval's file (never sent by the route; tested). The next failure (B2, c54) showed what such a reply looks like: a right answer with a full-width comma as a JSON separator. A reader sees a 502 and pays for a retry by hand. PROPOSALS, "Repair or retry a reply that is almost JSON".

## What the numbers do not show

- Claims written the way fans write them (paraphrase, nicknames, mixed language): the set's claims reuse the posts' words.
- English: 11 dev claims since 3-7, all right in run K; checked by Claude, not line by line by Yuhan.
- Variance beyond three runs; one model family (DeepSeek only, Yuhan's decision for Phase 3).
- The live route's own path (rate limit, CORS, the visitor's network): checked once live in v0.5.0, not here.
- Whether the reasons read well. Language and D-labels are counted; tone and accuracy of wording need a reader.
