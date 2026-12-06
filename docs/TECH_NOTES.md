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
