#!/usr/bin/env bash
# Usage: bash scripts/release.sh <version>      e.g. bash scripts/release.sh 0.2.0
#
# Cuts a release from dev, locally (DESIGN 11, CONTRIBUTING "Release"):
# checks everything first, then merges dev into main --no-ff, tags v<version>,
# and merges main back into dev. It never pushes: it prints the push command,
# and pushing stays a deliberate act. There is no override flag; if a check is
# wrong, fix the check.
set -euo pipefail

die() { echo "release: $*" >&2; exit 1; }

version=${1:-}
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "usage: release.sh <major.minor.patch>, got '${version}'"
tag="v$version"

root=$(git rev-parse --show-toplevel)
cd "$root"

# 1. Where we are.
[ "$(git symbolic-ref --short -q HEAD || true)" = dev ] || die "run it on dev (now on '$(git symbolic-ref --short -q HEAD || git rev-parse --short HEAD)')"
[ -z "$(git status --porcelain)" ] || die "the working tree is not clean"

# 2. In step with origin: dev pushed (so CI ran on it), main not behind.
git fetch --quiet --tags origin
# A fresh clone has no local main yet; `git switch main` would make the same branch.
git rev-parse -q --verify refs/heads/main >/dev/null || git branch --quiet --track main origin/main
[ "$(git rev-parse dev)" = "$(git rev-parse origin/dev)" ] || die "dev differs from origin/dev: push or pull first"
git merge-base --is-ancestor origin/main main || die "main is behind origin/main: pull main first"

# 3. The version is written everywhere a release says it.
py=$(sed -nE 's/^version = "([^"]+)"$/\1/p' backend/pyproject.toml | head -1)
js=$(sed -nE 's/^  "version": "([^"]+)",$/\1/p' web/package.json | head -1)
[ "$py" = "$version" ] || die "backend/pyproject.toml says '$py', not $version"
[ "$js" = "$version" ] || die "web/package.json says '$js', not $version"
grep -qE "^## $(printf '%s' "$version" | sed 's/\./\\./g')( |$)" CHANGELOG.md || die "CHANGELOG.md has no '## $version' section"

# 4. Not released already (the fetch above brought origin's tags).
! git rev-parse -q --verify "refs/tags/$tag" >/dev/null || die "tag $tag exists"

# 5. CI green on exactly this commit.
sha=$(git rev-parse dev)
bash scripts/ci_status.sh "$sha" || die "CI is not green on dev ${sha:0:7}"

# All checks passed: change things.
git switch --quiet main
git merge --quiet --no-ff dev -m "release: $tag"
[ -z "$(git diff dev main)" ] || die "main differs from dev after the merge (stopped on main, nothing tagged)"
git tag -a "$tag" -m "$tag"
git switch --quiet dev
git merge --quiet --no-ff main -m "chore: merge main back into dev after $tag"

echo "release: $tag is main $(git rev-parse --short main); dev merged back. Nothing pushed."
echo "Push when ready:"
echo "  git push origin main $tag dev"
