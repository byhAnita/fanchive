# Contributing

## Branches

| Branch | Role | Branches from | Merges into |
|---|---|---|---|
| `main` | Exactly what users run. Tagged on every release. **Never takes a direct commit.** | n/a | n/a |
| `dev` | Default working branch. Never deployed. Direct commits are fine. | `main` | `main` (`--no-ff`, on release) |
| `feat/<slug>` | Work worth abandoning cleanly, e.g. `feat/baidu-mirror` | `dev` | `dev` |
| `hotfix/<slug>` | One urgent bug in production, short-lived | `main` | `main` (`--no-ff`), then `main` → `dev` |

Rules:

- `main` only receives `--no-ff` merges from `dev` or `hotfix/*`, so it is never a state nobody tested.
- **After every release or deploy, merge `main` back into `dev`.**
- Name the long-lived branch `dev`, never after a release target (`dev-v0.2` belongs to nothing once the plan changes).
- Pull requests are optional while this is a solo project. CI runs on every push either way.
- The deploy script (once it exists) refuses to run off `main`, with a dirty tree, behind the remote, or with a red test suite. No override flag.

### Typical flows

Day-to-day work:

```bash
git switch dev
# ...work, commit...
git push
```

Work you may throw away:

```bash
git switch dev && git switch -c feat/baidu-mirror
# ...work, commit...
git switch dev && git merge --no-ff feat/baidu-mirror
git branch -d feat/baidu-mirror
```

Release (after the version bump and the CHANGELOG section are pushed to `dev` and CI is green on them):

```bash
bash scripts/release.sh 0.2.0     # checks, then merges dev into main --no-ff, tags v0.2.0, merges main back into dev
git push origin main v0.2.0 dev   # the script prints this; it never pushes itself
```

The script refuses, with no override flag, when: not on `dev`; the tree is dirty; `dev` differs from `origin/dev` or `main` is behind `origin/main`; the version in `backend/pyproject.toml` or `web/package.json` differs; `CHANGELOG.md` has no `## 0.2.0 (date)` section; the tag exists; or the `ci` run on that exact commit did not succeed (DESIGN §11).

Deploy the web app: Actions → **pages** → Run workflow on `main`. It deploys only a tagged commit on `main`.

Static mode (DESIGN §11.2; no `FANCHIVE_API_BASE` variable) also needs the data, pinned by hash:

1. Before the release, on `dev`: `cd backend && uv run fanchive export-static --out ../data/archive.json --sha256-out ../web/static-data.sha256`, then commit `web/static-data.sha256` with the version bump. `data/archive.json` stays local (git-ignored); **keep that exact file**: a new export has a new `exported_at`, so a new hash.
2. Release and push as above.
3. On GitHub: Releases → draft a new release for the tag `v0.2.0`, attach `data/archive.json` as `archive.json`, publish (a draft's assets cannot be downloaded by the workflow). With the GitHub CLI: `gh release create vX.Y.Z --verify-tag --title vX.Y.Z --notes-file <CHANGELOG section> "data/archive.json#archive.json"`.
4. Run the **pages** workflow (`gh workflow run pages.yml --ref main`, then `gh run watch <id> --exit-status`). It downloads the asset and refuses it unless its SHA-256 equals `web/static-data.sha256` in the tagged commit (`scripts/fetch_static_data.sh`).

Takedown in static mode: remove the post, export again, commit the new hash, release a patch version, attach the new file, deploy. Delete the old release's asset too.

Hotfix:

```bash
git switch main && git switch -c hotfix/search-timeout
# ...fix + regression test, commit...
git switch main && git merge --no-ff hotfix/search-timeout
git tag -a v0.1.1 -m "v0.1.1" && git push origin main v0.1.1
git switch dev && git merge main && git push
```

## Commits

Use [Conventional Commits](https://www.conventionalcommits.org/):

```
feat(baidu): parse mirrored weibo feed items
fix(search): use ~* instead of lower-casing the regex
docs(design): add normalization offset rule
test(sina_blog): add 2006 post fixture
chore(ci): cache uv dependencies
```

Types: `feat`, `fix`, `docs`, `test`, `refactor`, `perf`, `chore`, `ci`.
Scopes: `baidu`, `sina_blog`, `weibo`, `tieba`, `wayback`, `pipeline`, `normalize`, `db`, `search`, `api`, `agent`, `web`, `ci`, `design`.

## Before merging into `dev` or `main`

- CI passes: lint, type check, tests, build.
- New adapters and parsers come with fixtures and tests.
- Every bug fix comes with a regression test that fails against the unfixed code.
- Schema changes come with an Alembic migration.
- Docs are updated in the same commit as the behaviour change.

## Never commit

- Anything under `data/` (raw responses, snapshots, cookies)
- `.env` or any API key, cookie or token
- Large crawled samples. Fixtures must be small and trimmed, with ordinary users' names removed.

## Versioning

Semantic versioning: `MAJOR.MINOR.PATCH`. While below `1.0.0`, minor versions may break things.
