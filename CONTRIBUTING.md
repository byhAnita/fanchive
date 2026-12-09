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

Release:

```bash
git switch main && git merge --no-ff dev -m "release: v0.1.0"
git tag -a v0.1.0 -m "v0.1.0"
git push origin main v0.1.0
git switch dev && git merge main && git push
```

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
