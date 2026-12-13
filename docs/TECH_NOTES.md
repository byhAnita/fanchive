# Tech notes

One entry per technique: anything where a reader could ask "why not just do the simple thing". What it is, what it replaced, what it bought, what it costs. Features need no entry. Decisions about architecture live in [DESIGN.md](DESIGN.md) and [adr/](adr/).

## src layout, with a test that runs the installed console script (2026-12-06)

**What:** the package lives in `backend/src/fanchive/`, not `backend/fanchive/`. Python cannot import it just because the working directory is `backend/`; it has to be installed (`uv sync` installs it in editable mode into `backend/.venv`).

**Instead of:** the flat layout, where `import fanchive` works from the project folder whether or not packaging is correct.

**Why:** with a flat layout, tests pass even when `pyproject.toml` is wrong, because they import the folder, not the installed package. `tests/test_cli.py` runs the installed `fanchive` executable and checks its `--version`. Mutation-checked: pointing `[project.scripts]` at a missing function turns it red.

**Cost:** one extra folder level; `uv sync` must run before tests (CI does).

## Lockfile checked in CI: `uv sync --locked` (2026-12-06)

**What:** `backend/uv.lock` records the exact version and hash of every package, including transitive ones. `uv sync --locked` installs exactly that and fails if the lockfile no longer matches `pyproject.toml`.

**Instead of:** `pip install -e .` in CI, which resolves fresh on every run, so CI can test a different set of packages from the one on the laptop.

**Why:** CI and the laptop run the same versions, and a dependency added to `pyproject.toml` without re-locking fails CI instead of drifting silently.

**Cost:** re-run `uv lock` (or `uv add`) after editing dependencies by hand.

## CI actions pinned to commit SHAs, read-only token (2026-12-06)

**What:** `.github/workflows/ci.yml` names `actions/checkout` and `astral-sh/setup-uv` by commit SHA, with the tag in a comment. The workflow's token gets `permissions: contents: read`. uv itself is pinned (`version: "0.12.18"`).

**Instead of:** `actions/checkout@v7`, a tag the action's owner (or an attacker with their account) can move to different code.

**Why:** the repo is public and CI runs on every push; a moved tag would run new code with the job's token. Pinning makes an action update a visible diff.

**Cost:** updating an action means looking up the new SHA by hand: `git ls-remote https://github.com/actions/checkout 'refs/tags/v7*'` (for an annotated tag, use the `^{}` line).

## Guard against tracking local data: `scripts/check_tracked.sh` (2026-12-06)

**What:** a script that lists tracked files under `data/`, any `.env` / `.env.*` except `.env.example`, and `cookies*.txt`, and exits 1 if there are any. CI runs it first.

**Instead of:** relying on `.gitignore` alone.

**Why:** `.gitignore` only stops `git add` of untracked files. `git add -f`, or a file tracked before the ignore rule existed, gets past it. In a public repo, a tracked file is a published file. Mutation-checked in a scratch clone: each of `data/raw/x.json`, `.env`, `backend/.env.local`, `packs/cookies-weibo.txt` fails it; `backend/.env.example` passes.

**Cost:** CI catches it after the push, so the file is already on GitHub at that point and needs history cleaning. Run the script before pushing anything near `data/`.

## Adapter registry filled by discovery, not by a list (2026-12-06)

**What:** each adapter class carries `@register`, which files it under its pack `type` (`sina_blog`, later `baidu_mirror`). `source_class(type)` first imports every module in `fanchive/sources/` with `pkgutil.iter_modules`, so the decorator has run before the lookup. The `Source` protocol (`sources/base.py`) is structural: an adapter needs no base class, only the attributes and methods the protocol names.

**Instead of:** a dict in one file that maps names to classes and must be edited for every new adapter.

**Why:** a hand-kept list is the one thing that goes stale. `tests/unit/test_registry.py` checks the folder against the registry (every module except `base.py` registers a type) and runs the lookup in a fresh interpreter, where no adapter has been imported yet. Mutation-checked: removing `@register` or the discovery loop turns them red.

**Cost:** an import error in any adapter module breaks every lookup, not just that adapter's; and only `base.py` may sit in `sources/` without registering (helpers live in `normalize/`).

## HTML parsed into a tree (BeautifulSoup + lxml), not matched with regexes (2026-12-06)

**What:** `sina_blog.parse()` builds a tree with BeautifulSoup over the lxml parser and selects by id and class.

**Instead of:** the spike's regexes, which find the body with `.*?</div>` and break as soon as the body contains a nested `<div>` (the 2007 post does).

**Why:** old pages are invalid HTML. The 2010 post nests `<a>` inside `<a>`; lxml repairs that the way browsers do (it closes the outer link first), so the parser matches image links by `href` and is indifferent to which repair happened. Text extraction follows HTML rules: whitespace in the source collapses, and `<br>` and block elements become line breaks.

**Cost:** two dependencies (`beautifulsoup4`, `lxml`, which has compiled wheels for Windows and Linux) and slower parsing than a regex, irrelevant at 53 pages.

## Decode with the declared charset, strictly (2026-12-06)

**What:** `normalize/encoding.py` takes the charset from the `Content-Type` header, then from `<meta charset>` in the first 4 KB, and otherwise raises. `gb2312` and `gbk` are decoded as `gb18030`. Decoding is strict.

**Instead of:** `body.decode("utf-8", errors="replace")`, or letting BeautifulSoup guess.

**Why:** Sina blog post pages send `text/html` with no charset (probed); assuming a default would turn every Chinese character into mojibake. Old pages labelled gb2312 often contain characters only GBK has (镕, as in 朱镕基), and Python's `gb2312` codec rejects them; gb18030 is a superset of both. Strict decoding turns a wrong label into an error instead of silently replacing characters with `?`, which would corrupt search text.

**Cost:** a page with no declared charset fails until detection is added (planned when a source needs it, DESIGN §6).

## IANA time zone plus the `tzdata` package (2026-12-06)

**What:** platform times are parsed as `ZoneInfo("Asia/Shanghai")` and converted to UTC; `tzdata` is a runtime dependency. The pydantic `Document` rejects naive times and converts aware ones to UTC.

**Instead of:** a fixed `+08:00` offset, or relying on the system's zone database.

**Why:** China observed summer time in 1986–1991, which a fixed offset gets wrong (not relevant to 2005+ content, but a named zone costs nothing). Windows has no system zone database: without `tzdata`, `ZoneInfo("Asia/Shanghai")` raises `ZoneInfoNotFoundError` there (probed 2026-12-06). Linux CI would not have caught that.

**Cost:** one small dependency whose data must be updated now and then (`uv lock --upgrade-package tzdata`).

## Fixtures cut from raw responses by a script, plus synthetic pages (2026-12-06)

**What:** `scripts/fixtures/trim_sina_blog.py` slices the bytes of the parts the parser reads out of the spike's raw pages; `.gitattributes` marks `backend/tests/fixtures/**` `-text` so git never rewrites them. Expected titles and text live in `fixtures/sina_blog/expected.json`, written by hand from reading the pages. Shapes the two real posts lack (a plain `<img>`, a bare placeholder, `<br>` inside a paragraph, a page missing its title, time or body) are tested on small synthetic pages.

**Instead of:** committing whole pages (20 KB each, with sidebars and other users' names), trimming by hand, or generating the expected values from the parser's own output.

**Why:** slicing bytes keeps the real broken markup; parsing and re-serialising would have repaired it. The script makes the trim repeatable (re-running it gives identical bytes). Hand-written expectations test the parser against the page, not against itself. The synthetic pages exist because mutation testing found two checks the real fixtures could not exercise: every `<br>` sat next to a block boundary, and the missing-body check was masked by the missing-time check firing first.

**Cost:** fixtures can only be regenerated where `data/raw/` holds the spike files; expected values must be edited by hand if a fixture changes.

## Search folding one character at a time, official `opencc` package (2026-12-06)

**What:** `normalize/text.py`. `normalize()` folds text for search with a `str.translate` table that computes each code point on first use: NFKC, then OpenCC `t2s` on the character alone, then `casefold`, then whitespace to a space; a step whose result is longer than one character is skipped. Emoji codes are matched after folding and replaced by as many spaces. `simplify()` is the t2s step alone, for regex patterns. Documents and queries go through the same function.

**Instead of:** OpenCC's normal whole-string `t2s`, `unicodedata.normalize` and `.lower()` on the whole string, whitespace collapsing, deleting emoji codes; and the pure-Python `opencc-python-reimplemented`.

**Why:** every one of those can change the length, and the design needs `len(text_norm) == len(text)` so a match offset is the highlight offset (DESIGN §6). Whole-string t2s applies phrase rules (乾隆 stays 乾隆, 乾 alone becomes 干); a character converted alone has no neighbours, so the phrase rules cannot fire. Probed with `opencc` 1.4.2 (2026-12-06): 5,118 of ~100k CJK code points change, none to more than one character; converting all of them one by one takes 0.13 s. Package: the official `opencc` binding has wheels for Windows and manylinux (checked with `uv pip compile --python-platform ... --only-binary :all:`) and ships its dictionaries; `opencc-python-reimplemented` 0.1.7 installs into the same `opencc` import name, so the two cannot coexist.

**Cost:** false positives (a query 干 hits 乾隆); characters that fold to several (ﬁ, ß) are not folded; `text_norm` depends on the Python Unicode version and the OpenCC dictionaries, so it is derived data to recompute, never to migrate. Lone surrogates skip t2s (OpenCC raises on them).

## Property-based test for the length rule (Hypothesis) (2026-12-06)

**What:** `hypothesis` (dev dependency) generates arbitrary text, lone surrogates included, and checks `len(normalize(t)) == len(t)`; `@example` pins the hard inputs (a lone surrogate, U+FDFA which NFKC turns into 18 characters, ﬁ and ß, an emoji code next to a non-BMP emoji). A third test proves the generator can produce a surrogate.

**Instead of:** a hand-written list of tricky strings only.

**Why:** the rule must hold for all of Unicode, and the cases that break it are the ones nobody lists. Mutation-checked: 21 of 22 mutations red, twice; the survivor is an equivalent mutant (the one-to-one guard seen through `simplify()`, where t2s alone can never return two characters).

**Cost:** one dev dependency; random inputs, so the hard cases must be pinned with `@example` for mutation runs to be deterministic. `.hypothesis/` ignores itself.

## Crawl resume by replaying the run's manifest (2026-12-06)

**What:** each crawl run writes its responses into one folder plus `manifest.jsonl` (one line per request). `ctx.get(url)` first looks the URL up in that manifest; if it is there, the saved response (or the saved 404) is returned from disk. A stopped crawl is resumed by running the same adapter loop again from the top: everything already fetched replays from disk in milliseconds, and the network sees only the rest (DESIGN §5.5).

**Instead of:** a checkpoint per adapter (a page number for the blog, a `ctime` cursor for the Baidu mirror) saved after each step and read back on start.

**Why:** the adapter stays a plain loop with no resume code, so each new adapter cannot get resume wrong; cursors that come from response bodies (the mirror's `data.query`) are re-read from the saved bodies for free; and a resumed run stays one consistent snapshot, because its list pages are not fetched again. Tested: a crawl stopped by a network failure after 3 requests resumes in the same folder and requests only the 3 URLs it had not saved.

**Cost:** an unfinished run resumed much later still uses its old list pages (start fresh with `--new-run`); each run folder keeps a full copy of the source (1.3 MB for the blog's 53 responses); one response can be fetched twice if the process dies between saving the body and writing its manifest line.

## Fetch policy in one client, tested on a fake transport and a fake clock (2026-12-06)

**What:** `fetch/http.py` holds the whole request policy: user agent, redirects, a rate limiter with a 3 s floor, retries with fixed waits for connection errors and 429/5xx, `NotFound` for 404/410, stop on anything else. Tests build the real `Fetcher` with an `httpx.MockTransport` (a function that answers requests) and a fake clock whose `sleep` advances time and records the wait. `tests/conftest.py` patches `httpx.HTTPTransport.handle_request` to raise, for every test, and one test proves the patch fires.

**Instead of:** mocking `httpx.Client.get`, or real sleeps in tests.

**Why:** everything above the socket is the production path, so the tests check the real retry and stop rules by counting the requests the fake site saw; waits are asserted exactly (`[10, 30, 90]`, `[3.0] * 5`) and the suite stays at about 3 s. The autouse guard turns the rule "never call live platforms in tests" from a convention into a failure.

**Cost:** the fake site answers with the trimmed fixtures, not the live site; the real crawl at the end of step 3 is the check that the two agree (53 of 53 fetched, 51 of 51 posts parsed).

## Packs: `yaml.safe_load`, then each adapter's own pydantic model (2026-12-06)

**What:** `packs.py` reads the pack with `yaml.safe_load` and validates each source entry with the config model of the adapter its `type` names (`extra="forbid"`). Entries whose adapter does not exist yet get the common fields checked. Keys must be unique and usable as a folder name.

**Instead of:** reading the YAML into dicts and letting each adapter pick its keys.

**Why:** a typo in a pack (`blog_hots`) or an unquoted id that YAML reads as a number fails at load time with the file and the entry named, instead of crawling with a default. On its first run the loader found four disabled sources in `packs/lina.yaml` without a `name`; they now have one. `safe_load` only builds plain data; `yaml.load` with the full loader can construct arbitrary Python objects from tags (tested with a `!!python/object/apply` tag).

**Cost:** two dependencies (`pyyaml`, `httpx`); a source type without an adapter is checked only loosely until its adapter exists.

## Schema: hand-written migration, reviewed as SQL, checked against the ORM without a database (2026-12-06)

**What:** the schema lives in two places: SQLAlchemy tables in `db/tables.py` (what the code uses) and Alembic migrations in `db/migrations/versions/` (what a database gets, step by step). `alembic upgrade head --sql` prints the migrations as SQL with no database. `tests/unit/test_schema.py` renders both as `CREATE TABLE` / `CREATE INDEX` statements and requires the same set.

**Instead of:** autogenerating the migration from the tables and trusting it, or checking agreement only on a live database.

**Why:** reading the printed SQL caught doubled constraint names (`ck_sources_ck_sources_role`; fixed with `op.f()`), which the Python hid. The drift test runs in CI today, with no Postgres: 11 of 11 mutants went red (nullable column, dropped index, dropped foreign key, timestamp without zone, unique key on `platform`, a role added to `models.Role` with no migration, among others). Alembic's own `compare_metadata` needs a database and ignores what a `CHECK` contains.

**Cost:** two copies of the schema, held together by that test; the test sees only what the offline SQL prints, so a data step inside a future migration needs a test on a real database (step 4b).

## Schema choices: `(source_key, external_id)`, `CHECK` instead of `ENUM`, the length rule in the table (2026-12-06)

**What:** documents are unique on `(source_key, external_id)`; `role` and `date_precision` are `text` with named `CHECK` constraints; `CHECK (char_length(text_norm) = char_length(text))` (DESIGN §4.3).

**Instead of:** `(platform, external_id)` as first planned; Postgres `ENUM` types; trusting `normalize()` alone for the length rule.

**Why:** under `platform=weibo` the mirror's ids (Baidu `feed_id`) and a later direct crawl's (Weibo `mid`) are two id systems, and a collision would make the upsert overwrite another post silently. An enum value cannot be dropped or renamed without rebuilding the type; a check is replaced in one migration. The length check makes a highlight offset bug impossible to store, whatever code writes the row.

**Cost:** a post reached through two sources is two rows until `origin_id` links them; one `source_key` can belong to only one pack entry.

## Load: an upsert that skips unchanged rows (`ON CONFLICT ... DO UPDATE ... WHERE ... IS DISTINCT FROM`), counted with `xmax` (2026-12-06)

**What:** `fanchive load` sends every document as `INSERT ... ON CONFLICT (source_key, external_id) DO UPDATE SET <all columns> WHERE <stored row> IS DISTINCT FROM <new row>` in any column except `id`, `fetched_at` and `raw_path`. `RETURNING (xmax = 0)` gives one row per insert (true) or update (false); a row the `WHERE` skipped returns nothing, so `unchanged = sent - returned`. Parsing happens before the transaction; the four writes (source, aliases, documents, run) share one transaction (DESIGN §4.3).

**Instead of:** a plain upsert (every reload rewrites every row: a new row version each time, `raw_path` churns to the newest run, and the counts say nothing); delete then insert (new ids every load, so anything that points at a document breaks); reading every row first and comparing in Python (one more round trip, and a race with any other writer).

**Why:** a reload of the same run writes nothing, and the integration test checks that through each row's `xmin` (the transaction that last wrote it), not through the counts the code reports about itself. Comparing every column, not only `content_hash`, catches a new title, new media or a new `parser_version`; mutants that compared only the hash, or dropped the `WHERE`, went red. Real load of `lina_blog` into the dev database: 51 inserted, then 51 unchanged on the reload.

**Cost:** `xmax = 0` reads a Postgres system column, a widely used idiom but not a documented contract. `IS DISTINCT FROM` on every column is a full comparison per row, fine at hundreds of rows; at Phase 4 sizes, comparing `content_hash` plus a hash of the other columns would be cheaper. Postgres refuses an `ON CONFLICT DO UPDATE` that touches one row twice, so `load` refuses a run that holds one `external_id` twice before it opens the transaction.

## Integration tests on a real Postgres, schema built by the migrations (2026-12-06)

**What:** `tests/integration/` runs against the database in `TEST_DATABASE_URL` (the compose Postgres, database `fanchive_test`). The session drops the `public` schema and runs `alembic upgrade head`; each test starts from empty tables. Without the variable the tests skip; a database whose name does not end in `_test` is refused before anything is dropped.

**Instead of:** SQLite, or mocking the database.

**Why:** what `load` relies on exists only in Postgres: `ON CONFLICT ... WHERE`, `xmax`/`xmin`, `jsonb`, the `CHECK` constraints. Building the schema through the migrations also tests the migrations, and `alembic.autogenerate.compare_metadata` on the migrated database must return no difference from `tables.py`. The rollback test injects a failure into the last write: a mutant that wrote in autocommit mode (each statement on its own) failed that test and only that one. 29 mutants in all, every one red.

**CI (2026-12-07):** the workflow starts a `postgres:16` service container (the compose image) with a throwaway password and runs the same suite against it. It also sets `REQUIRE_TEST_DATABASE=1`: without it, a URL lost from the workflow would make all 12 database tests skip and the run stay green. Rehearsed locally with the same image and env: 158 passed; with the flag and no URL, the 12 error.

**Cost:** the tests need Docker running locally, and each CI run waits for Postgres to start (a few seconds; the health check gates it).

## A client with no cookie jar: per-request state comes from the run folder (2026-12-07)

**What:** the fetcher's `httpx.Client` gets a cookie jar whose policy refuses every cookie, so it neither stores a `Set-Cookie` nor sends one. An adapter that needs a cookie sends it as a header on that request (`ctx.get(..., headers=)`), built from the run's saved responses: the Baidu mirror reads the visitor token from its saved home page and sends `Cookie: Hmery-Time=<token>` with every list call (DESIGN §5.4, §5.5).

**Instead of:** httpx's default jar, which keeps the cookie the home page sets and sends it back on its own. That is how the spike worked, in one process.

**Why:** resume replays saved responses from disk, and a replayed response sets no cookie. With a jar, a fresh run would send the cookie and a resumed run would not, so the bug would show only on resume, days later. A test of a fresh run would pass, because the jar would quietly fill in what the adapter forgot. Without a jar, the two runs send identical requests, and a fresh-run test catches a missing cookie. Tested: a second request after a `Set-Cookie` carries no `Cookie`; a mirror crawl stopped after its first list page resumes in a new process, sends only the missing page, and sends it with the saved token as cookie and parameter.

**Cost:** each adapter that needs a cookie must say so explicitly; a source whose cookies change on every response (a session) would need its own handling in the adapter.

## Keyword search with `strpos`, not `LIKE` (2026-12-07)

**What:** a search term matches when `strpos(text_norm, :term) > 0` (or the same on `coalesce(title_norm, '')`), with the term as a bound parameter (DESIGN §7.2).

**Instead of:** `text_norm LIKE '%' || :term || '%'`, the usual way to write "contains".

**Why:** in `LIKE`, `%` and `_` are wildcards and the backslash escapes, so a term like `100%` or `a_b` would have to be escaped first, and a missed escape silently widens the search. `strpos` takes the term literally, so there is nothing to escape and nothing to forget. A mutant that swapped `strpos` for `LIKE` went red on the `100%` and `a_b` tests. Both run as a sequential scan; at ~325 rows either is instant.

**Cost:** neither uses an index. If keyword search gets slow on the Phase 4 corpus, the fix is a bigram index (pg_bigm, which needs an ADR), and then `LIKE` comes back with escaping, because that is what the index serves.

## A statement timeout per search, and the total in the same statement (2026-12-07)

**What:** `search()` runs in its own transaction and first calls `set_config('statement_timeout', '2000', true)`. The `true` makes it `SET LOCAL`: it ends with the transaction and never leaks to the next user of the pooled connection. A cancelled statement (SQLSTATE 57014) becomes `SearchTimeout`; an invalid pattern (2201B) becomes `BadQuery` with Postgres's own message. The page query also carries `count(*) OVER ()`, so one statement returns the rows and the total.

**Instead of:** a timeout only for regex queries, or one set on the role or database; a separate `count(*)` query for every page.

**Why:** one rule for every query is simpler than deciding which queries are risky. `set_config` takes bound parameters, `SET LOCAL` does not. Tested by holding an `ACCESS EXCLUSIVE` lock from another connection: the search is cancelled after 200 ms instead of waiting. **Trap:** on a page past the end, no row comes back, so the window count disappears with the rows and the total would read 0. In that case one plain `count(*)` with the same conditions runs; a mutant without it went red.

**Measured, so code was removed:** I first added a separate `regexp_like('', pattern)` check, assuming Postgres compiles a pattern only when a row reaches it. The mutant that removed the check survived. A probe showed why: Postgres 16 refuses a bad pattern even on an empty table, literal or prepared, because it compiles the pattern while planning. The check was dead code; it is gone, and a test pins the behaviour (a bad pattern with filters that leave no rows is still a `BadQuery`).

**Cost:** a regex search that legitimately needs more than 2 s on a larger corpus is refused; then the limit or an index has to change, measured first.

## Highlights: keyword positions in Python, regex positions from Postgres, sent as segments (2026-12-07)

**What:** for keywords, `str.find` on the row's `text_norm` finds every occurrence (overlapping ones too). For a regex, Postgres's `regexp_instr(..., 'i')` gives the first match's start and end. Spans are merged, cut to an 80-code-point window and sent as `[{text, hit}]` segments of the original `text` (DESIGN §7.3, DATAFLOW §3).

**Instead of:** re-running the regex in Python to find positions; sending offsets to the PWA.

**Why:** Python's `re` and Postgres's regex engine are different dialects and can disagree on what matches, so the engine that matched also says where. A literal substring has one answer in both, so Python may find keyword positions. Offsets in code points would break in JavaScript, which counts UTF-16 units (an emoji like 🐱 is two); segments carry no offsets. Test: an emoji outside the BMP before a regex hit still highlights exactly `2008`.

**Cost:** only the first regex match is highlighted. A window counted in code points can cut a multi-code-point emoji (a flag) in two; none is in the demo.

## `title_norm` filled inside its own migration: add, fill, then constrain (2026-12-07)

**What:** migration 0002 adds `documents.title_norm` as a nullable column, fills it for stored rows by calling `normalize()` in Python, and only then adds the CHECK: `(title IS NULL) = (title_norm IS NULL) AND (title IS NULL OR char_length(title_norm) = char_length(title))`.

**Instead of:** a SQL-only migration (Postgres cannot run OpenCC, so it cannot compute the value); adding the CHECK `NOT VALID` and waiting for the next `load` to fill the rows; emptying the table and reloading.

**Why:** the column must be right for rows that already exist, and only `normalize()` can compute it. Importing app code into a migration is normally avoided (0001 freezes its value lists for that reason), but `title_norm` is derived data that every `load` rewrites from the current code, so a later `normalize()` change is picked up anyway. Checked on the dev database: 51 titled rows filled, and the following reload of both sources reported 0 updated, so the migration wrote exactly what `load` writes. The CHECK's first half is there because a CHECK passes when its expression is NULL: `char_length(title_norm) = char_length(title)` alone accepts a title with no `title_norm`. A mutant with that shorter CHECK went red on the "title without norm" test.

**Cost:** this migration depends on today's `normalize()` and OpenCC; offline `--sql` output has no fill step (a fresh database has no rows to fill).

## The search model is the API's query string, unknown parameters refused (2026-12-07)

**What:** `/api/search` takes `query: Annotated[SearchQuery, Query()]`, FastAPI's query-parameter model. The model the CLI already validates (DESIGN 7.1) defines the parameters: aliases are the names (`all`, `from`), lists are repeated parameters, and `extra="forbid"` turns an unknown parameter into a 422. A regex Postgres refuses (`BadQuery`) is turned into a 422 of the same shape (`loc ["query", "regex"]`, `type bad_regex`) by an exception handler.

**Instead of:** one `Query()` argument per parameter in the endpoint, a second copy of the names, limits and messages that could drift from the CLI's.

**Why:** one model, one set of rules. Forbidding extras matters more for a search than elsewhere: a typo like `?al=厉娜` would be ignored and the query would list every document. The same 422 shape for every query error lets the PWA show each one next to its field. Probed on FastAPI 0.165.2 before planning; mutants that changed the `bad_regex` type or `loc` went red.

**Cost:** the API's parameter names are tied to the model's aliases; renaming one is a breaking API change.

## Response models as an allowlist, checked from the OpenAPI schema (2026-12-07)

**What:** every endpoint declares its response model (`DocumentOut`, `SourceOut`, `SearchPage`), so only named fields leave the server. `api/schemas.py` holds `NEVER_SENT` (`text_norm`, `raw_path`, `author_hash`, ...). A unit test walks the generated OpenAPI schema, every response of every path through every `$ref`, and fails if a property has one of those names; another checks each name in `NEVER_SENT` is a real column of `documents`. The privacy rules of DESIGN 5.3 run in `public_document()`, where a row becomes a response.

**Instead of:** returning rows or `model_dump()` of the stored document; a test per endpoint listing its forbidden fields.

**Why:** a new column must never be published by accident, and a guard that has to be edited for each new endpoint will be forgotten for one. Derived from the schema, it covers endpoints that do not exist yet. Mutants that added `raw_path` to `DocumentOut`, `fetched_at` to `SourceOut` and `text_norm` to the nested `SearchResult` all went red, and so did a misspelt name in `NEVER_SENT`.

**Cost:** the guard checks field *names*. An internal value copied into an allowed field (say, `text_norm` returned as `text`) passes it; the document test compares exact values for that reason.

## Synchronous endpoints, default `no-store`, opt-in caching (2026-12-07)

**What:** the endpoints are plain `def`, so FastAPI runs them in its thread pool. A middleware sets `Cache-Control: no-store` on any response that has no `Cache-Control`; the search, document and sources endpoints add `public, max-age=60` through a dependency. Error responses come from exception handlers and never carry that header, so they are `no-store`.

**Instead of:** `async def` with an async driver; setting a cache header per response by hand; caching by URL prefix in the middleware.

**Why:** `search()` and the engine are synchronous; an async engine would be a second path for the same queries, with nothing measured that asks for it, and the 2 s statement timeout bounds how long a thread is held. For caching, the safe default is "not cached", and an endpoint opts in where it is declared. A 60 s public cache is safe because the data changes only on `load` or snapshot import. Mutants removing the opt-in from each of the three endpoints, or the middleware, went red.

**Cost:** the thread pool has a size limit (AnyIO's default, 40); under load requests wait for a thread. A load shows up to 60 s late in browsers and caches.

## A database that is down, faked at the driver (2026-12-07)

**What:** the 503 tests build `create_engine("postgresql+psycopg://", creator=connect)` where `connect()` raises `psycopg.OperationalError`.

**Instead of:** an engine pointed at `127.0.0.1:1`, a closed port.

**Why:** measured: each closed-port test took 10.0 s on Windows (it retries a refused connection until the 10 s connect timeout), 0.01 s with the fake. SQLAlchemy wraps the error from `creator` exactly as it wraps a real refusal, so the handler under test sees the same `OperationalError`.

**Cost:** it does not test the real connect timeout; `test_db_engine.py` covers that setting.

## Display data and the API schema as committed, generated files with a drift test (2026-12-09)

**What:** `fanchive export-web` writes the pack's display part (name, theme colour, profile facts with sources) to `web/src/generated/pack.json`; `fanchive openapi` writes the API's OpenAPI document to `web/openapi.json`. Both are committed. `tests/unit/test_export.py` builds both in memory and fails when the committed copy differs, with the command to regenerate in the message. The web app reads `pack.json` at build time and makes its TypeScript API types from `openapi.json` (7b).

**Instead of:** an `/api/pack` endpoint the PWA calls on start; generating the files only inside the web build; types written by hand in the web app.

**Why:** the theme colour has to be known before the first paint and in the web manifest, and the cover has to work offline; fetched at start, the page would flash the default colour and show a blank cover offline. Committing the files means the web app builds with no Python and no database, and a reviewer sees in the diff what reaches the browser. The test keeps the copy honest: a changed fact in `lina.yaml` or a renamed response field fails the backend suite until the file is regenerated, in the existing CI job, so 7a needed no CI change. 31 mutants on 7a went red, among them one that leaked the pack's source keys into the export and one that wrote with `write_text` (CRLF on Windows).

**Cost:** a fact or colour change needs a rebuild and redeploy of the web app, not just a pack edit; one build serves one pack. Two more files to regenerate by hand when the API changes (the test says which command).

## Previous and next document by row-value comparison (2026-12-09)

**What:** for 更早 / 更晚 the document endpoint returns `prev_id` and `next_id`: `WHERE (published_at, id) > (:t, :id) ORDER BY published_at, id LIMIT 1`, and the mirror image for prev, across every source.

**Instead of:** comparing `published_at` alone; numbering the documents and returning position plus or minus one; computing the whole ordered list per request.

**Why:** two documents can share a timestamp (three do in the test). With time alone, `>` skips the others at the same second and `>=` returns the document itself, a loop. The pair (time, id) is a total order, so each step moves exactly one place. This is keyset ("seek") navigation: two index lookups, no offset, no stored position to keep current when a load adds rows. On the dev database the chain from the first post (2007-03-16) walks all 325 documents once each, and every `prev_id` points back. Mutants on each comparison and each tie-break order went red.

**Cost:** an `id` is a random UUID, so the order among equal timestamps is arbitrary (but stable). Open for Phase 4: whether the chain should step only through `idol` rows once fan sources exist.

## Emoticons as a media type, counted in SQL (2026-12-09)

**What:** the blog parser types the platform's inline smileys `emoticon` (four URL prefixes, measured on the saved run: 39 of 188 blog media); search results carry `image_count` and `video_count`, counted in Postgres with `jsonb_path_query_array(media, '$[*] ? (@.type == "image")')`.

**Instead of:** filtering smiley URLs out at query time; sending the whole media list with each search result and counting in the browser.

**Why:** what a URL means is a fact about the platform, and the adapter is where platform facts live; a URL pattern in the search SQL would be the second place that knows Sina's paths. The reload went through the normal `load` (51 rows updated, a second reload 0), no migration. Counting in SQL keeps each result small; a post in the dev database has up to 11 media. On the dev database: 695 images, 43 videos, and 6 posts that held only smileys now show no photos.

**Cost:** a new smiley host on some other platform is a parser change and a reload. The jsonpath string needs an explicit cast to Postgres's `jsonpath` type, or the driver sends it as `character varying` and Postgres finds no such function (seen: `UndefinedFunction` with the cast removed).

## Theme colours derived by contrast ratio (2026-12-09)

**What:** `web/src/theme/palette.ts` computes every colour from three inputs: the pack colour, the two scheme grounds, one colour per platform. Text shades are the input mixed toward black (light scheme) or white (dark) in 1 % steps until the WCAG 2 contrast ratio reaches 4.5:1; text on the idol fill is dark ink or white, whichever contrasts more.

**Instead of:** hand-picked shades per scheme (the sketch's #B85600 link colour), written into CSS.

**Why:** a second pack with another colour gets legible text with no designer, and the numbers are tests, not claims. Writing the rule settled an open item: the sketch's source colours fail on the dark ground (teal 3.7:1, navy 2.2:1, calculated), so dark mode now uses #378A82 and #667EA2. For #FF8D25 the derived light link is #B0611A (4.6:1) rather than #B85600 (4.8:1). 46 of 46 web mutants went red, including the dark shade computed with the light rule.

**Cost:** a mixed shade is a little greyer than one a designer would choose; the ratio is a floor, not a judgement of taste. The scheme grounds are written twice (CSS for the first paint, TypeScript for the maths); a test reads `global.css` and compares.

**Update, colour pass (2026-12-09):** the grounds, cards, lines and ink are now derived too (neutral bases tinted a few per cent toward the pack colour), and each text colour is fitted against **every ground it can sit on** (page and card), because a shade fitted to the page alone measured 4.3:1 on the cream card (calculated). Bars and borders get their own 3:1 shade (WCAG 1.4.11); the 7b bars were 2.3:1. The test runs the rules over six pack colours, not only #FF8D25, which found two cases the orange pack never shows: a mid-tone green fill that no text colour reaches 4.5:1 on (the fill now moves), and white snowflakes invisible on a pale-yellow cover (the flake colour is now derived). 25 of 25 mutants red. The "written twice" cost above is gone: see the next entry.

## Theme colours written into `index.html` at build time (2026-12-09)

**What:** a 15-line Vite plugin (`web/src/theme/vitePlugin.ts`, `transformIndexHtml`) runs `palette.ts` on `pack.json` and writes one `<style data-theme>` block into `<head>`: a rule per `data-scheme` with every colour variable. It runs in `vite dev` and `vite build` alike.

**Instead of:** 7b's split, where `global.css` held the scheme greys by hand (a test kept them equal to `palette.ts`) and `main.tsx` set the idol variables after the bundle loaded.

**How that fell short:** derived grounds cannot live in a hand-written CSS file without a second copy, and anything set by the bundle arrives after the first paint, so the page would flash its fallback colours.

**What it bought:** one source for every colour, present before any script runs; the boot script picks the scheme and the matching rule already exists. Source colours became CSS variables too (`var(--src-<platform>, var(--src-unknown))`), so an unknown platform falls back to grey in CSS rather than in component code. A test scans every CSS file for `var(--x)` and fails on any name nothing defines.

**Cost:** `vite.config.ts` now imports from `src/theme/`, so those three files follow Node's module rules (`.ts` extensions, a JSON import attribute) for Vite's planned native config loader. Twice, right after an edit to one of them, a whole vitest run failed at setup with "failed to find the current suite"; not reproduced in later runs or by repeating the edit (**cause unknown**). The mutation runner reruns a mutant when it sees that message, so it cannot count as red. *Update, 7c:* it is not tied to these files. Five more times in one afternoon, a whole run failed the same way right after several files were written (new modules, new test files), and kept failing on every rerun for about 30 to 60 seconds, then passed with nothing changed. Ruled out: the on-disk module cache (`node_modules/.vitest-cache`, moved aside: still failing), the pool (`--pool threads` failed once in the same window), and the code (the same tree passed a minute later). It did not come back on `touch`, on a content edit, on a new file nothing imports, or on a new module imported by tested code. Still **cause unknown**. The runner now waits 10 s between reruns, up to 12 times, and reports a mutant it could not decide instead of calling it red or survived. CI starts from a clean checkout and has not shown it. *Update, 7d:* twice more, each on the first run after files were written (`vite.config.ts` and new tests; PNGs written into `public/icons/`, which a test imports), and passing 7 to 20 s later. Moving `node_modules/.vite` aside, to make Vite rebuild its dependency cache, did not bring it back: not that either. *Update, 2026-12-13 (reply-language batch):* the longest spell yet. A Python mutation runner (`subprocess.run(..., shell=True)`, 20 s between tries) and then a Bash loop capturing `out=$(npx vitest run ...)` both saw the message on every try, 21 in all over about 8 minutes, on mutated and on restored code. Right after, the same command run directly with its output piped into `grep` passed on the first try, mutated or not, and the three mutants went red that way. The only difference found between the two ways of running it is how the output was captured; that is a clue, not a cause (**cause unknown**). Also seen in this batch: one full run with 1 failed test of 400, and its name not captured; the next five full runs were all green.

## Display settings before the first paint, kept honest by a differential test (2026-12-09)

**What:** a 20-line inline script in `web/index.html` reads the stored theme, text size and language and sets `data-scheme`, `data-text` and `lang` on `<html>` before any CSS or bundle loads. `display.test.ts` runs that exact script text in jsdom for 26 stored-value and system-setting cases and compares the attributes with what `src/display/settings.ts` computes.

**Instead of:** applying the settings from React after the bundle loads (a white flash for dark-mode users on every visit); or one implementation shared by both (an inline script cannot import a module).

**Why:** two implementations of one rule drift silently; a differential test (same inputs to both, outputs must match) turns drift into a red build. Writing it found a dead branch in the script (a language check whose result never changed the output), now removed.

**Cost:** jsdom runs inline scripts in its own inner window, which the test's `window` and `vi.stubGlobal` cannot patch; the `matchMedia` stub is therefore itself a script run first. The file opts into `runScripts: "dangerously"`.

## API types generated from the committed OpenAPI file, not committed themselves (2026-12-09)

**What:** `npm run gen` turns `web/openapi.json` into `web/src/generated/api.ts` (openapi-typescript); npm `pre*` scripts run it before dev, typecheck, lint, test and build. The output is git-ignored.

**Instead of:** committing `api.ts` with its own drift check (DESIGN 9.2 first said so).

**Why:** a file that is rebuilt before every use cannot be stale, so it needs no check; `openapi.json` stays the one committed copy and its drift test (backend job) covers the chain. A renamed API field is a TypeScript error in the web app.

**Cost:** a fresh clone shows red imports in the editor until the first `npm run gen` (any npm script does it). openapi-typescript 7.13 accepts only TypeScript 5.x while TypeScript 7 is current; typescript-eslint stops below 6.1, so the web app pins TypeScript 5.9.

## Search state in the URL, read strictly, tested as a round trip (2026-12-09)

**What:** `web/src/search/url.ts` maps the address bar to a typed `SearchQuery` and back. The URL uses the API's own parameter names, so the results page forwards the same query to `/api/search`. `parseSearch` returns the query plus a list of *problems*: a key it does not know, or a value it cannot read (`page=abc`, two `regex`). With any problem the page calls nothing and says which part it could not read, with a link to the search without it. The test writes a table of queries to URLs and reads each one back, which must give the same query and no problems.

**Instead of:** the usual lenient reader that ignores what it does not recognise, or keeping the search in React state and pushing a URL now and then.

**Why:** a fan shares a link to "everything from 2008" or to one search, and the link must mean the same on another phone, so all of the state lives in the URL (DESIGN 9). Leniency would undo §8.1: the API refuses `?al=厉娜` because ignoring it lists every document, and a web app that dropped the key before calling would bring the widening back one layer up. The round trip is the property that matters ("whatever the app writes, it reads back the same"), and it covers both directions with one table.

**Cost:** a hand-edited link with a typo shows a notice instead of a best guess. Range checks (years, term length) stay in the API, so those come back as a 422 after one request, not before.

## API errors classified once, from structured bodies (2026-12-09)

**What:** the client keeps the status and the parsed JSON body on `ApiError`, and a request that never got an answer becomes `NetworkError`. One pure function, `describeError(error, online)` in `web/src/api/errors.ts`, turns any failure into one of seven kinds: a bad query with its fields, database down, timeout, not found, offline, unreachable, unknown. Each page renders the kind. The 503 kind comes from the body's `type`, a 422 is split by `loc[1]` into fields, and `navigator.onLine` separates offline from a server that does not answer. Whether a retry button appears is derived from the kind (`canRetry`): a timed-out search would be stopped again, so it gets none.

**Instead of:** each page inspecting `response.status` and showing `error.message`, or matching on the English `detail` text.

**Why:** the error table in DESIGN 9.2 7c is a contract between the API and the UI. Written once as a pure function, it is tested as a table without rendering anything, and both pages show the same thing for the same failure. Matching on `type` instead of text is the reason 7a added `type`: a reworded server message cannot change what the user sees. Mutants that dropped the `loc[0] === "query"` check or merged the two 503s went red.

**Cost:** a new error kind needs a case in the function, a string pair in zh/en and a row in the table; the type union makes a missing case in `ErrorCard` a compile error.

## One loading hook: results tagged by key, the old request aborted (2026-12-09)

**What:** `useLoad(load, key)` in `web/src/api/useLoad.ts`. On a new `key` (the search's query string, a document id) or a retry, it aborts the previous `fetch` with an `AbortController`, and it stores each answer together with the key and attempt it belongs to. What it returns is "loading" unless the stored answer's key matches the current one.

**Instead of:** the common `useEffect(() => { fetch(...).then(setData) }, [key])`.

**Why:** that version has a race. Tap 2007, then 2008 quickly. If the 2007 answer arrives last, it overwrites 2008, and the page shows the 2008 strip over 2007's posts. Aborting the old request stops most of that, and tagging the answer covers the rest (an answer already on its way when the abort came): an answer for another key is never shown. It also means the page never flashes the old results under a new query. A mutant that showed any stored answer, whatever its key, went red.

**Cost:** `load` must depend only on `key`, because the effect reruns on the key and not on the function. Nothing enforces this: the project has no `eslint-plugin-react-hooks`, which was proposed in 7b and not added.

## Links from the data drawn only for `http:` and `https:` (2026-12-09)

**What:** every `href` built from API data (`url`, `archive_url`) goes through `safeHref`, which parses the string and returns it only for those two schemes; anything else is drawn as no link.

**Instead of:** `<a href={doc.url}>`. React escapes text, but it does not stop a `javascript:` URL in an `href`, which runs when tapped (React 19 only warns).

**Why:** the API's strings come from crawled pages and are data (DATAFLOW §5). Our parsers write `https://` URLs today, but one bad page or adapter later should not become script on our origin. A test feeds `javascript:alert(1)` and checks that no such link exists.

**Cost:** a post whose URL is not http(s) has no "open the original" button.

## Service worker: the app shell precached, the API left to the network, updates on the next launch (2026-12-09)

**What:** `vite-plugin-pwa` generates `sw.js` with Workbox at build time (`web/src/pwa/config.ts`). It precaches the whole build (HTML, JS, CSS, icons, the manifest: 9 files, 462 KiB), each with a content hash, and answers every navigation with the cached `index.html` except `/api/...`. It has no runtime routes, so API calls go to the network as if there were no worker. `registerType: "prompt"` with no prompt UI: a new version installs in the background and takes over only when every tab or the installed app has been closed.

**Instead of:** no service worker (the app does not open offline, and iOS treats the home-screen icon as a bookmark), a hand-written worker (cache names and cleanup by hand, easy to get stale files forever), caching API answers too, or `autoUpdate`.

**Why:** the users read in time order, often on the move; the cover, the reading settings and About should open with no signal, and the error then has to be "现在离线", not a browser error page. Caching search answers would show yesterday's archive with no sign of it, the "plausible data hides the failure" trap; the archive changes only on a load, and the API's own `max-age=60` already covers repeats. `autoUpdate` reloads the page when a new version arrives, under a reader in the middle of a post. Checked in real Edge (Playwright, `vite preview`): worker active, offline the home page and About open, a new search and a document page show the offline state, back online a search works.

**Cost:** a release reaches a reader one launch late, and a broken release stays until they relaunch twice. The browser's HTTP cache still applies under the worker: a search made less than a minute before going offline still shows its answer (found by the real-browser run, which first failed because of it). Offline on the iPhone cannot be checked before https (Phase 2): a service worker needs https or `localhost`. `npm audit` reports 4 moderate advisories in `glob` / `minimatch` under `workbox-build`; they run at build time over our own `dist/`, and the suggested fix is a downgrade to `vite-plugin-pwa` 1.1.0. The plugin adds 329 packages to `web/package-lock.json` (Workbox brings its own Babel and Rollup; dev dependencies only, none reach the bundle).

## App icons derived from the pack colour, PNGs checked against their SVG by hash (2026-12-09)

**What:** `pwa/icon.ts` builds the icon SVG from the pack colour through `palette.ts` (the light cover's gradient, its flake colour, the snowflake geometry shared with the React icon in `icons/snowflake.ts`). `scripts/render_icons.py` (`npm run icons`) writes the SVG, renders the 192, 512 and 180 px PNGs with Playwright and the installed Edge, and records the SVG's SHA-256 in `public/icons/icons.json`. `pwa.test.ts` fails when the committed SVG differs from what the pack colour gives today, or when `icons.json` names another SVG.

**Instead of:** hand-drawn PNGs, or a rasterizer in the build (`@vite-pwa/assets-generator`, which brings `sharp`, a native image library).

**Why:** the colour is the pack's, so a second pack or a colour change must not leave an orange icon behind; a drift test catches that, the same pattern as `pack.json` and `openapi.json`. Comparing PNG bytes would fail on any renderer change, so the test checks the chain instead: pack colour → SVG text (exact) → PNGs (by the recorded hash). iOS needs a PNG `apple-touch-icon`, so an SVG alone is not enough.

**Cost:** rendering is a developer-machine step (Edge plus `uv`), not part of `npm run build` or CI. The hash proves the PNGs were rendered from this SVG, not that the renderer drew it well: the 512 px icon was looked at by eye once.

## The control family as one CSS module, with two derived control colours (2026-12-09)

**What:** `web/src/ui/controls.module.css` holds every control's look (icon button, chip, toggle chip, primary and secondary pill, segmented pair, field, card), applied as classes to the element that carries the meaning: `<button>`, `<a>`, router `<Link>`, a `<label>` around a hidden radio or checkbox (its state drawn with `:has(input:checked)`). `palette.ts` derives two more colours from the pack colour: `--tint` (the page ground 16 % light / 22 % dark toward the pack colour) and `--line-accent` (the pack colour faded toward the ground for as long as it keeps 1.8:1 on bg and surface). UI text and idol marks are fitted on the tint as a third ground; source colours are not, because they never sit on it. Emoji come from one file, `ui/glyphs.json`, drawn `aria-hidden` by `Glyph`; a test scans the source for `<Glyph name=...>` and fails on an unused or undefined glyph.

**Instead of:** a React component per control (`<Button variant=...>`), the plan's first wording; or each screen styling its own buttons, which is how 7b-7d ended up with five shades of "a button" (Yuhan: "like a new frontend guy just finished the features").

**Why:** a component per control needs a polymorphic `as` prop to be a button here, a link there, a radio label elsewhere, and every one of those is a place to lose a role or a keyboard behaviour. Classes keep the element and change only the look. The two derived colours keep the second-pack promise of the colour pass: a blue pack gets blue tints and borders with no designer. Fitting text on the tint changed the light idol text from #B0611A to #A15917 (4.52:1 on the tint, calculated).

**Cost:** nothing enforces that a screen uses the classes instead of new local styles; review has to. `:has()` needs iOS Safari 15.4 or later. A 1.8:1 border is below the 3:1 WCAG 1.4.11 asks of a component boundary that alone identifies it; here the tint ground and the text identify the control, and selected states use the 3:1 `--idol-mark`.

## mypy strict on the package, not on the tests (2026-12-10)

**What:** `uv run mypy` checks `backend/src/` with `strict = true` and the pydantic plugin (`[tool.mypy]` in `pyproject.toml`); CI runs it after the format check. The package ships a `py.typed` marker (PEP 561), so anything that imports it is type-checked against it too. Adapters declare their constants as `ClassVar` and take any `SourceConfig`, narrowed by `own_config()` in `sources/base.py`, which raises `TypeError` on another adapter's config.

**Instead of:** no type checker (Phase 0 to 1; ruff does not check types), or mypy over `tests/` too.

**Why:** the first strict run found 17 errors. Most were missing annotations, but two were real contract gaps. (1) In `Source` and the adapters, the class attribute `type` shadows the builtin inside the class body, so `ClassVar[type[SourceConfig]]` named the attribute, not the builtin: the protocol said nothing checkable about `config_model` (now `builtins.type`). (2) Neither adapter satisfied the `Source` protocol: their constants were instance attributes to a checker, and their constructors took only their own config while the protocol promised any `SourceConfig`. The registry finds an adapter by a string from the pack, which no checker can follow, so the narrowing is now a runtime check at that one boundary, with a test that tries every adapter on every other adapter's pack entry. Tests stay unchecked: with untyped bodies checked they gave 27 errors, nearly all deliberate bad inputs (`enabeld=`, a field by its alias) or `Optional` values the test has just asserted; silencing those adds noise and no safety. Running the tests is their check.

**Cost:** one more dev dependency pair (`mypy`, `types-PyYAML`) and a slower CI job (about 10 s locally on a warm cache, **unmeasured in CI**). `# type: ignore` is not used anywhere; keep it that way, or name the error code. opencc, Starlette's `app.state` and `json.loads` return `Any`, so their results are annotated where they enter typed code, which a checker cannot verify.

## One build for any base path, checked on the built files (2026-12-10)

**What:** the app's path prefix comes from Vite's `--base` (`/` locally, `/fanchive/` on GitHub Pages) and nothing else. The router reads `import.meta.env.BASE_URL`; the web manifest leaves `start_url`, `scope` and `id` to vite-plugin-pwa, which sets them to the base; icon paths in the manifest are relative (a browser resolves them against the manifest's own URL); the `apple-touch-icon` link takes the base from Vite's resolved config. `src/pwa/base.build.test.ts` runs a real `vite build --base /fanchive/` inside vitest and checks the output: every local `src`/`href` in `index.html`, resolved as a browser would from the deep link `/fanchive/d/123`, stays under `/fanchive/`; the manifest's start, scope and icons resolve under it; the service worker registers at `/fanchive/sw.js` with scope `/fanchive/`.

**Instead of:** the manifest and head tags written with root paths (`/`, `/icons/...`), which is what v0.1.0 shipped: correct at `/`, a 404 for every icon and the wrong install scope under `/fanchive/`. Or a test of `webManifest()`'s return value only.

**Why:** the config functions are not the artifact: the plugin fills in fields, Vite rewrites URLs, and the manifest is resolved by the browser. A unit test of the config could not have caught the plugin's defaults or a URL Vite does not rewrite; the build test reads what Pages would serve. Mutation-checked: root `apple-touch-icon`, root `start_url`/`scope`, a root icon path, and a head plugin that ignores the resolved base each go red (4 of 4). Then the `/fanchive/` build in Edge on the dev database: deep links to a search and a post, About, service-worker scope `/fanchive/`, no 4xx.

**Cost:** about a second more test time (the build runs in vitest's node environment, so `src/test/setup.ts` skips its DOM reset there), and an output folder under `node_modules/.cache/`. Pages has no single-page fallback, so the deploy copies `index.html` to `404.html`: a first visit to a deep link gets the app with HTTP status 404 (invisible to a reader, visible to a crawler).

## Release and deploy as gated scripts, tested against a throwaway origin (2026-12-10)

**What:** `scripts/release.sh VERSION` refuses unless the release is in order (DESIGN 11: on `dev`, clean, level with `origin`, versions and CHANGELOG agree, tag new, every `ci` run on that commit green), then merges, tags and merges back, and never pushes. `scripts/ci_status.sh SHA` asks the public GitHub API for the `ci` runs on that exact commit. `.github/workflows/pages.yml` deploys only by hand, only from `main`, only a `v*`-tagged commit, only with an https API address, and only after the same web checks as CI.

**Instead of:** the four git commands in CONTRIBUTING typed by hand, as for v0.1.0 (each step was checked by eye: `git diff dev main` empty, CI read with curl). Or a Pages workflow on every push to `main`.

**Why:** a release by hand is right while someone is careful; the gate makes "CI was green on exactly this commit" and "the version is the same in both packages" mechanical. It is tested by `rel_test.sh` (scratchpad, not committed: it needs the repository's history) in a clone with a local bare origin and a CI stub committed into the clone's template: 12 refusals, each matched by its own message so a later check cannot pass for it, and the success path (two-parent merge on `main` with the old `main` first, annotated tag on `main`, trees equal, `main` merged back, nothing pushed). Every check and step was then deleted or broken one at a time (15 mutants); each turned the harness red. Writing the harness found a dead check: a remote-tag lookup after `git fetch --tags` can never fire, so it was removed.

**Cost:** the CI check needs the network and a public repository (no token); `node` parses the JSON because Git Bash has no `jq`. Pushing stays a separate command, on purpose. The Pages workflow's guards were run as shell snippets locally (no tag, the tagged commit, five API addresses); the workflow itself has not run on GitHub (**unverified** until go-live).

## Static mode as a snapshot of the API's own answers (2026-12-10)

**What:** `fanchive export-static` writes `archive.json` by calling the API's own read functions, not by querying tables: `sources` is `list_sources()`, `documents` is `get_document()` for every id, `rows` is `search()` with an empty query, `sort=oldest`, paged through like a client would. Each row also carries its Asia/Shanghai `year`, computed with the same zone the search filter's year bounds use. The file's shape is a pydantic model (`static.Archive`) built from the response models, and its JSON Schema is added to `web/openapi.json` as components, so the PWA's generated types cover it and the existing drift test notices a change. The browser filters rows by equality, slices pages, and reverses the list for `newest` (DESIGN 11.2).

**Instead of:** a SQL dump of `documents` shaped for the browser, or the browser computing years, order and snippets from the full text.

**Why:** everything that decides what the public sees (the DESIGN 5.3 privacy rules, the never-sent columns, snippets, earlier/later links, which year a post at midnight belongs to) already lives in those functions and their tests. A second path to the same answers would be a second implementation that can drift. The tests compare the file with the running API's answers through `TestClient`: `/api/sources`, every `/api/documents/{id}`, every `/api/search` page oldest and newest, and each year's rows against `/api/search?from=Y&to=Y`. Mutation-checked: 13 of 13 red (wrong sort, no paging, UTC year, reordered documents, no count check, indented output, the schema merge skipped or overwriting FastAPI's, the never-sent guard not walking the archive, hash file and data file changed).

**Measured** (dev database, 325 documents): 517 KB, 107 KB gzipped (the draft's 200-300 KB estimate was low): documents 345 KB (of which media lists 136 KB), rows 172 KB (snippets repeat the start of each text).

**Cost:** 1 + 2 x 325 + 7 queries per export (fine at this size, about a second). The export is not one transaction, so a `load` running at the same time is caught by a count check, not prevented. FastAPI leaves `default` out of output schemas and pydantic does not, so a model shared by the API and the archive keeps FastAPI's version; a test checks the two agree apart from `default`.

## Deploy data as a release asset pinned by a committed hash (2026-12-10)

**What:** the static site's data (`archive.json`) is not in git. The release commit holds only its SHA-256 (`web/static-data.sha256`, written by `fanchive export-static --sha256-out`); the file itself is attached to the GitHub Release of the tag. `pages.yml` downloads it and `scripts/fetch_static_data.sh` refuses it unless the hash matches, then the file is copied into the built site (after the build, so the service worker does not precache it). This is content addressing: the commit names the data by its hash, the bytes live elsewhere.

**Instead of:** committing `archive.json` (simplest; but every post's full text would stay in git history and in every fork, and a takedown would mean rewriting public history), or downloading "the latest asset" with no check (whatever is attached at deploy time would go out, reviewed or not).

**Why:** the reviewed, tagged commit decides exactly which bytes are published, and a takedown is an export, a new hash and a redeploy, with no history rewrite. The script was run locally on a good file (accepted, byte-identical copy), a tampered one (one space added: refused), a missing asset, a non-hex, a short and a missing hash file (each refused with its own message, no file left behind). 4 mutants, each caught by its own expectation: without the final compare a tampered file goes through, which is the one that matters; the three format checks only make the message clearer (the compare would refuse those inputs too).

**Cost:** a manual upload step in each release (`gh` is not installed; web UI). The exact exported file must be kept until it is uploaded: a new export has a new `exported_at` and so a new hash. Copies already downloaded by visitors survive a takedown (ETHICS). The workflow side has not run on GitHub yet (**unverified** until the first deploy).

## One compose file for the server, with only the reverse proxy exposed (2026-12-11)

**What:** `docker-compose.prod.yml` runs three containers: `db` (Postgres 16, no published port), `api` (an image built from `backend/Dockerfile`), `caddy` (the only service with ports, 80 and 443). Caddy is a reverse proxy: it terminates HTTPS and forwards `/api/*` to `api:8000` over Docker's internal network; every other path is a 404. It gets and renews its certificate from Let's Encrypt by itself (automatic HTTPS) for `API_HOST`. The image installs runtime dependencies from `uv.lock` in their own layer (`uv sync --no-install-project` before the source is copied), so a code change rebuilds in seconds; it runs as a non-root user. Settings come from `.env.prod`, which exists only on the server (generated password, mode 600); `deploy/env.example` lists the names (not `.env.prod.example`: `check_tracked.sh` refuses every `.env.*` but `.env.example`, and widening a guard to fit a file name is the wrong direction).

**Instead of:** `uv run fanchive serve` under systemd with Postgres from apt and nginx + certbot (three things installed and configured by hand on one machine, none of it in the repo), or a PaaS (reachability from China unknown per provider, DESIGN 11).

**Why:** the whole server is two files in git plus one secret file, so moving providers (DESIGN 11.3: Stockholm may not reach China well) is: install Docker, copy the checkout, write `.env.prod`, `pg_restore` the dump, `up`. Measured on the laptop and then the server, the same file: 325 documents restored, search over HTTPS, CORS only for the Pages origin, HTTP redirected to HTTPS, ports 5432 and 8000 closed from outside, about 130 MB RAM for all three containers on the 2 GB server.

**Cost:** Docker on a small machine (about 100 MB of its own). Images are built on the server (no registry), so a deploy needs a build there. `sslip.io` is a third party: its DNS answer is the only thing tying the name to our IP, and it shares Let's Encrypt's per-domain rate limits with everyone using it; our own domain replaces it with one `.env.prod` value. Postgres data lives in a named volume: `docker compose down -v` deletes it.

## Search rate limit: a token bucket per client, behind one trusted proxy (2026-12-11)

**What:** `api/ratelimit.py` keeps a token bucket per client in the API process: each client starts with 30 tokens, a search takes one, tokens come back at 30 per minute up to the 30 cap. Empty bucket: 429 with `Retry-After`. The client is the IPv4 address, or the IPv6 `/64` (one home or phone usually holds a whole `/64`, so per-address limits on IPv6 count nothing). The address comes from uvicorn's proxy-header middleware, which reads `X-Forwarded-For` **only** when the connection comes from Caddy's fixed container addresses (`--forwarded-allow-ips`); Caddy itself overwrites whatever `X-Forwarded-For` a client sends. The compose network has IPv6 so that Docker forwards IPv6 clients by NAT, keeping their address, instead of through its userland proxy, which replaced every IPv6 client with the gateway `172.18.0.1` (measured on the server with `netstat` in the Caddy container).

**Instead of:** no limit (one script can keep the database busy: each regex search may run its full 2 s timeout); a limit in Caddy (the stock image has no rate-limit module, a custom build is one more thing to maintain); Redis or a library such as slowapi (one process needs neither; one small class with an injectable clock is fully testable); a fixed window per minute (allows double the rate across a window edge).

**Why:** a reader paging and tapping years stays far under 30 a minute, a script is held to one search every 2 s. The tests drive the bucket with a fake clock, and run uvicorn's real middleware to show a forged header is ignored from an untrusted sender. On the server: 31 searches 200, the 32nd 429; a forged `X-Forwarded-For` logged as the real sender.

**Cost:** memory per client (at most 10000 buckets, least recently used dropped, which lets someone with many `/64`s reset buckets); the buckets reset on restart; many fans behind one carrier NAT share a bucket. Changing Caddy's address in the compose file without changing `--forwarded-allow-ips` silently turns every visitor into one client: they sit next to each other in `docker-compose.prod.yml`. Today the `sslip.io` name has no AAAA record, so the IPv6 half is ready but unused until our own domain.

## Eval sets before model code, with a held-out split (2026-12-11)

**What:** `eval/search.jsonl` (31 queries with the posts that answer them) and `eval/claims.jsonl` (60 claims, 20 per label, with the posts that settle them), written before any embedding or LLM code. Claims are split 20 dev / 40 test: prompts may be tuned on dev only, test is run for reported numbers. Gold posts are named `source_key/external_id`. One loader (`evalsets.py`) serves the unit test, `fanchive eval check` and the later eval commands. Each line has `checked: false` until Yuhan agrees with it.

**Instead of:** trying the model on a few claims by hand and judging the answers by eye (no number, and the next prompt change cannot be compared with the last), or one set used for both tuning and reporting (the reported accuracy would include what was tuned to).

**Why:** the search set already says something before 3-2: today's keyword search finds 41 of 45 relevant posts for the 17 exact and variant queries (the 4 misses are on the topic without the word, such as 首张专辑 for 新专辑) and 2 of 44 for the 14 paraphrase and English ones (run on the dev database, 2026-12-11; whole query as one term, all results). That gap is what embeddings must close, and now it is a number. Claims include traps written on purpose: a post that is on the topic but does not settle it (`near`), a gap in the archive (2010-2018) that is not evidence, cross-post inference (an event date from a countdown post).

**Cost:** Claude drafted every line, from the archive only; until Yuhan checks them they are one reader's judgement, and 3-5 refuses unchecked files. 60 claims gives wide error bars (one claim is 2.5 points of test accuracy). Three posts about private disputes and choices are left out on purpose (DESIGN 10.1), so the set does not test the hardest real questions.

## Vectors in Postgres (pgvector), one row per document and model (2026-12-11)

**What:** the `pgvector/pgvector:0.8.7-pg16-trixie` image (official Postgres 16 plus the extension) and a table `embeddings(document_id, model, input_sha256, embedding vector, embedded_at)`. Ranking is `ORDER BY embedding <=> :query` (cosine distance) with the same filters as keyword search. No index: an exact scan of 324 rows. ADR 0002.

**Instead of:** a vector database next to Postgres (a second service to run, back up and keep in step, and the year and source filters copied into it), or numpy over every vector on each query (fine at 324 rows, does not grow). Also instead of a `vector(384)` column on `documents`: that holds one model only, and the comparison needed three side by side.

**Why:** one service and one backup; a filter is a `WHERE` clause shared with keyword search. The image swap was checked first: same Postgres 16.16 and glibc 2.41 as the old image, so the existing volume was reused (a glibc change reorders `en_US.utf8` text and silently corrupts text indexes).

**Cost:** an untyped `vector` column cannot take an HNSW index; when one is needed it is an expression index per model, `((embedding::vector(384))) WHERE model = 'e5-small'`. The image is no longer the plain official one, so a pgvector upgrade is an image change. Reflection did not know the type at first, and the migration drift test then *skipped* that column without failing (a warning only); registering `vector` with the dialect made it compare, checked by a mutant.

## Embedding models run with ONNX Runtime, pinned by file hash (2026-12-11)

**What:** each model is a spec (`embed/specs.py`): Hugging Face repo and commit, the SHA-256 of every file, pooling (mean over real tokens, or the first token), the query and passage prefixes, the token limit. `fanchive models fetch` downloads into `data/models/` and refuses a file whose hash differs. The encoder (`embed/encoder.py`, about 60 lines) tokenises with `tokenizers`, runs the model's ONNX export with `onnxruntime`, pools over the attention mask and scales to length 1.

**Instead of:** `sentence-transformers` (pulls PyTorch, over a gigabyte installed: too much for the 2 GB server), or `fastembed` (hides pooling and prefixes, which are exactly what differs between these three models), or downloading "the latest" files (a model that changes under the same name makes old vectors silently incomparable).

**Why:** the steps that decide quality are in plain sight and tested with a tiny tokenizer and a fake session; the same code runs all three models. Checked against bge-m3's own `sentence_embedding` output: our CLS pooling differs by at most 7e-9. e5 needs `query: ` / `passage: ` in front of the text (its model card); leaving them out is a silent quality loss, so a test pins them.

**Cost:** fp32 e5-small takes about 0.75 GiB in memory after loading, 1.1 GiB at the peak while loading (laptop, Windows): too close for the 2 GB server. The int8 file is the next measurement (it lost 0.05 recall; the fix turned out to be the tokenizer, next entry). `tokenizers` brings `huggingface-hub`, `fsspec`, `hf-xet` and `tqdm` with it, unused by us. `onnxruntime` ships no type information: a mypy override for that module only. Its Linux build (1.32) reports to Microsoft (`mobile.events.data.microsoft.com`, seen in a packet capture) unless `ORT_DISABLE_TELEMETRY=1` is set when it is imported; `load_encoder()` sets it, a subprocess test checks the order (DESIGN 10.1 step 4 action 1). In the Linux image (cgroup `memory.peak`): API with the model 941 MiB loading peak, 616 MiB steady; `embed` of all 324 posts 935 MiB peak.

## e5-small's tokenizer from its sentencepiece file, not tokenizer.json (2026-12-11)

**What:** e5-small (an XLM-R model) tokenises through `onnx/sentencepiece.bpe.model` and the `sentencepiece` package, with the XLM-R id mapping done in our code (`XlmrSentencePiece` in `embed/encoder.py`, about 30 lines: `<s>` 0, `<pad>` 1, `</s>` 2, `<unk>` 3, every other piece one place up; cut at 510 pieces, wrap, pad). The spec field `tokenizer_kind` says which reader a spec uses; MiniLM and bge-m3 stay on `tokenizer.json`.

**Instead of:** the repo's `tokenizer.json` through `tokenizers` (what 3-2 used), or the int8 weights file.

**Why:** measured on the laptop, loading `tokenizer.json` costs 251 MiB (a 250k-word vocabulary held as Rust strings and maps); the sentencepiece file costs 41 MiB. e5-small after loading went from 776 to **561 MiB** with the same weights, so no quality is lost: the ids are the same on every dev-database document and every eval line, and the vectors equal the stored ones (max difference 0 over 324 documents). The int8 weights saved more memory (443 MiB) but lost 0.05 recall@10. The models test (`pytest -m models`) keeps `tokenizer.json` as a reference and checks ids and vectors against it.

**Cost:** one more runtime dependency (`sentencepiece`, wheels for Windows and manylinux x86-64). The id mapping is ours to get right: a wrong offset still runs and gives plausible but worse vectors, which is why the models test compares against the reference instead of checking that search "still works". `tokenizer.json` stays in the spec's files (17 MB on disk, never loaded outside the test). The loading peak is unchanged (about 920 MiB on Windows): it comes from ONNX Runtime reading the 470 MB weights file, and no session option lowered it.

## Hybrid ranking by reciprocal rank fusion (2026-12-11)

**What:** two ranked lists for one query, keyword (documents matching any space-separated term, most terms first) and vector (cosine distance), each cut at 50, fused by RRF: every document scores `1/(60 + rank)` in each list it is in, summed. `search/hybrid.py`.

**Instead of:** vector search alone, or a weighted sum of the two scores. Scores from a keyword count and a cosine distance are on different scales; a weight between them has to be tuned and drifts when the model changes. RRF only uses ranks, so it needs no tuning. `k = 60` is the value from the original paper (Cormack, Clarke and Büttcher, 2009) and keeps rank 1 from dominating.

**Why:** measured on the search set (DESIGN 10.1 "3-2 results"): with e5-small, vector alone 0.87 recall@10, hybrid 0.89, keyword 0.52; on exact queries vector alone loses some keyword hits (0.93) and hybrid keeps them (0.97). With a weaker model the gain is larger: MiniLM vector 0.54, hybrid 0.79.

**Cost:** two queries instead of one. A Chinese query has no spaces, so its keyword side is the whole query as one term (today's search behaviour). No word segmentation for now.

## The semantic sort: model loaded at startup, refused without vectors (2026-12-11)

**What:** `sort=semantic` in `/api/search` ranks the free text `q` by the hybrid ranking above, cut to the top 50. `fanchive serve` loads the model once at startup when `SEMANTIC_MODEL` is set, and refuses to start if the model files are missing or no document has a vector for that model (`api/semantic.py`). With no model, `sort=semantic` answers 503 `semantic_unavailable`; keyword search does not change.

**Instead of:** loading the model on the first semantic search, and falling back to keyword ranking when the model or the vectors are missing. Lazy loading puts the 1.5 s load and the loading peak (923 MiB on the laptop) on a visitor's request, at a time nobody is watching the memory. The fallback is worse: with no vectors the vector list is empty, so RRF returns the keyword list in keyword order, and results labelled "by relevance" would be keyword results that nobody could tell apart.

**Why:** the failure moves to where someone sees it: the deploy, which watches the container start and its memory. Measured on the laptop with the dev database: startup prints 324 documents with a vector, 0 without; a whole semantic search takes 50-90 ms (embedding the query 16-24 ms, keyword list 10 ms, vector list 5-19 ms) against 14 ms for a keyword search.

**Cost:** the API needs the database at startup when the sort is on (before, it connected on the first request), and the API process holds about 560 MiB for its whole life. A count of 50 is a ranking, not a number of matches, so the PWA has to word it differently (DESIGN 10.1, step 3). Documents loaded after the last `embed` run are only counted in the startup line, not refused: `fanchive embed` has to follow every `load`.

## Retrieval metrics: recall@10 and nDCG@10 (2026-12-11)

**What:** for each query in the search set, recall@10 (the share of its relevant posts in the top 10) and nDCG@10 (the same hits weighted by position, a hit at rank r counting 1/log2(r + 1), divided by the best possible for that query). Means overall and per kind. `evalsearch.py`, `fanchive eval search`.

**Instead of:** trying queries by hand and judging by eye, or one accuracy number. Recall says whether the posts are found at all; nDCG says whether they are near the top, which matters on a phone where a fan reads the first few cards.

**Why:** it turned the model choice into numbers and overturned the expectation: e5-small (118M parameters) beat bge-m3 (568M) on this archive. Per-kind columns show where a model fails: MiniLM found neither traditional-character query.

**Cost:** 31 queries: one query moves the overall mean by about 0.03, so small differences are noise. Relevance is yes/no. The set was written by Claude from the archive and checked by Yuhan; queries written by real fans might differ.

## Fact-check calls: the visitor's key, a fixed provider list, no automatic retry (2026-12-12)

**What:** `POST /api/agent/verify` takes the visitor's own DeepSeek key in `Authorization: Bearer`, uses it for one request and keeps it nowhere (`agent/llm.py`). The provider's address and models come from a list in code (`agent/providers.py`), never from the request or the environment. The call is a plain `httpx` POST with JSON mode on and thinking off. A blank reply (DeepSeek's documented JSON-mode failure) is retried once; nothing else is retried.

**Instead of:** a server-side key (our secret, our bill, a red line), a provider URL in the request (the usual "any OpenAI-compatible endpoint" BYOK form), and the `openai` SDK. A URL from the request lets anyone make our server call any address, including the cloud metadata service: server-side request forgery (SSRF). The SDK retries failed calls twice by default, and with BYOK each retry spends the visitor's money without asking.

**Why:** the allowlist is the SSRF guard. A 422 test sends a `base_url` field and an unknown provider, and neither reaches the network. Every paid call is visible: the response carries `attempts`, tokens and an estimated cost, so the visitor sees what they paid. The key never reaches a log or a response. A canary test turns every logger to DEBUG, runs a success, a provider 401 whose body repeats the key, a double blank and a bad header, and searches every record and every body for the key. The 36 mutants include one that adds the provider's error text to our message, and it goes red.

**Cost:** one more place to update when DeepSeek changes model ids or prices. The price table carries the date it was read, and the cost is labelled an estimate: Chinese public holidays are not modelled, so they show the peak rate. The key passes through our server, so visitors have to trust it (the About page has to say so, 3-4). No SDK means no streaming and no typed responses; neither is needed for one short JSON answer.

## Citations checked on the server by normalized substring (2026-12-12)

**What:** every quote the model returns must occur in the document it names, after both go through `normalize()`, the same folding search uses (`agent/citations.py`). A quote that fails is dropped. A `supported` or `contradicted` verdict with no quote left becomes `not_enough_evidence` with `downgraded: true`. The model sees short refs `D1`..`D8`, which the server maps back to document ids.

**Instead of:** trusting the model's quotes, or asking a second LLM call to judge them. A made-up quote reads exactly like a real one; a second call doubles the cost and is itself a model that can be wrong.

**Why:** it is cheap and certain. A substring test either finds the text or it does not. `normalize()` makes it fair to the model, which often rewrites traditional characters as simplified or full-width forms as half-width (tested: 錄節目 matches 录节目, ＨＥＬＬＯ matches hello). Quotes shorter than 2 characters after folding are refused, because one character occurs almost anywhere. Short refs avoid a 36-character UUID the model could miscopy.

**Cost:** a quote that paraphrases a real post is dropped, so the check can downgrade a verdict that was right. 3-5 counts how often (`dropped_quotes`, `downgraded`). It proves the words exist, not that they support the verdict: a real quote can still be misread. That is what the claim eval's per-class accuracy measures.


## Claim retrieval: IDF-weighted character bigrams, then the vector list (2026-12-12)

**What:** the fact-check's keyword side cuts the normalized claim into overlapping two-character pieces of each Chinese run (Latin letters and digits stay whole) and scores each post by the sum of `ln(N / df)` over the pieces it contains, in one SQL statement (`search/bigrams.py`). The top 6 by that score go into the prompt first; the vector list fills the last 2 (`blend()` in `agent/verify.py`).

**Instead of:** the search box's hybrid retrieval (whitespace terms + vectors, merged by RRF). The search box gets short queries like `忘`; a claim is a sentence, and Chinese has no spaces, so the whole sentence was one term that matched nothing. Only the vector list ranked, and e5-small's sentence vectors found a gold post for 21 of 40 claims. Raising the top-k from 8 to 32 only reached 27.

**Why:** bigrams are how search engines index Chinese when no word segmenter is used (Elasticsearch's CJK analyzer does the same). A two-character piece is roughly the size of a Chinese word, and IDF makes rare pieces count and the idol's name (in most posts) count for nothing. Measured on the 40 eval claims with gold posts: bigrams alone 34, plain RRF with the vector list 30 (the vectors pushed exact matches out), **6 bigram + 2 vector slots 37**. Verdicts on the dev split went from 14/20 to 20/20 (real DeepSeek calls); every earlier miss had been "the documents do not mention this".

**Cost:** one `strpos` per piece per post on every verify (a 300-character claim is ~300 pieces × 325 posts here, a few ms); an archive many times bigger needs an index (PROPOSALS). The eval claims were written from the posts' own wording, which flatters word overlap; a fan's paraphrase or an English claim leans on the 2 vector slots. The 6/2 split was chosen while looking at the test split too, so it is tuned, not blind (DESIGN 10.1, live smoke run).

## The visitor's key in the browser: module memory, storage only on request (2026-12-12)

**What:** the check page (`web/src/check/keyStore.ts`) keeps the visitor's key in a JavaScript module variable. It survives moving between pages in the tab and is gone on reload. Ticking **记住在这台设备上** copies it to `localStorage` under `fanchive.key.<provider>`; unticking deletes that copy at once, and 忘记密钥 clears both. The key is sent only as `Authorization: Bearer` (`web/src/api/agent.ts`). The last result is kept the same way (`check/session.ts`), so opening a quoted post and coming back does not throw away a paid answer.

**Instead of:** `localStorage` by default (the usual BYOK form: the key stays on the device for good, readable by any script that ever runs on the origin), or `sessionStorage` (survives a reload, which brings little, and is still storage that someone has to clear).

**Why:** the safe default is that nothing stays once the tab is closed. Storage is the visitor's explicit choice and easy to undo. A canary test fills in the key, runs a success and every error kind (some with the key in the server's `detail` and the browser's error text), then searches the rendered page, the title, every request URL and body, and every console call; the only place the key may appear is the header. The client's network error carries only the path, never the browser's message, which could repeat the request.

**Cost:** a reload means typing the key again unless the visitor opts in. A remembered key is as safe as the origin: a script injected into the page could read it (the PWA loads no third-party scripts). Module memory is per tab, so two tabs ask twice.

## The fact-check eval: every answer stored, the report computed from the file (2026-12-13)

**What:** `fanchive eval claims` (`evalclaims.py`) runs each claim of one split through `verify()`, the function the route calls, and writes the whole run (each claim row, the full response or the failure with the model's raw reply, the retrieved and quoted posts by stable key, the git commit, the flags) to `data/eval-runs/`, rewritten after every claim. The printed report is a pure function of that file; `--report PATH` prints it again with no call.

**Instead of:** the 3-3 smoke script, which called the HTTP route, slept 13 s between claims for our own rate limit, printed one line per claim, and dumped the bodies at the end.

**Why:** a grader is code too, and its bugs are found after the money is spent. With the run on disk, a fix to a metric (or a new metric) is a free recount, never a paid rerun; and a stopped run keeps what it paid for. Calling `verify()` in process measures the agent, not the route (the route's own parts, rate limit, header, CORS, were checked live in v0.5.0), and needs no server or sleep. Posts are named by `<source_key>/<external_id>`, so a run file means the same thing in any database. Measured: the first run found a labelling gap (c26's gold list misses two posts that contradict the claim just as well) without any further call, by reading the stored quotes.

**Cost:** three eval-only knobs in `verify()` (`documents=`, `max_output_tokens=`, `docs_first=`), left at their defaults by the route. The run file holds model output, which may repeat claim text: it stays under `data/`, never committed.

## Whole archive as a cached prefix vs retrieval, measured (2026-12-13)

**What:** the eval's baseline `--context all --layout docs-first` puts every post (325, about 18,000 tokens) before the reply language and the claim, so all calls share one prefix that DeepSeek caches.

**Instead of:** the shipped prompt order (rules, claim, then the documents), which is right for retrieval (the documents differ per claim, only the rules can be cached) and wrong for a fixed document set: the claim, first, changes the prefix on every call.

**Measured (test split, deepseek-flash):** claim first, whole archive: 1.5% of input cached, $0.108 per 40 claims. Documents first: 94-99% cached, $0.0054 per 40 claims, LLM latency median about 0.98 s. Retrieve-8 (shipped): $0.0032-0.0066 per 40 claims, about 0.70 s. Accuracy, three runs each: whole archive 96.7% mean, retrieve-8 83.3% (EVAL.md).

**Cost:** DeepSeek caches per account, so with visitors' own keys each visitor's first check is uncached (about $0.0027, calculated, not yet measured); the archive must stay small enough for the context window.

**Shipped in 3-6 (2026-12-13, Yuhan's OK):** the default for `POST /api/agent/verify`. Two parts make it safe to ship rather than an eval trick:
- **A size guard with a fallback, not a hard limit.** Past `ARCHIVE_MAX_CHARS` (40,000 code points of titles and texts; 12,029 now) `verify()` falls back to retrieve-8 with the claim first, the layout measured for retrieval. Each layout has its own golden file. The response and the log line say which context served the check (`context`, `given`), so a fallback is visible, not silent.
- **A server switch as the rollback.** `AGENT_CONTEXT=retrieved` restores v0.5.0's behaviour with a container restart, no new image.
Shipped-path runs (EVAL.md I, J): dev 20/20; test 94.2% with the relabelled set (97.5% with the 3-5 labels), $0.0167 for 120 checks, about 0.9 s median.
