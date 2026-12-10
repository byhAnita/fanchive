#!/usr/bin/env bash
# Usage: scripts/ci_status.sh <full commit sha>
# Exits 0 only if the `ci` workflow ran on exactly that commit and every run of it
# concluded `success` (DESIGN 11). Reads the public GitHub API: no token, so it
# works only while the repository is public. The repository comes from `origin`.
set -euo pipefail

sha=${1:?usage: ci_status.sh <full commit sha>}
case "$sha" in
  *[!0-9a-f]* | "") echo "ci_status: '$sha' is not a commit sha" >&2; exit 2 ;;
esac
[ ${#sha} -eq 40 ] || { echo "ci_status: need the full 40-character sha (the API ignores short ones)" >&2; exit 2; }

url=$(git remote get-url origin)
slug=$(printf '%s\n' "$url" | sed -nE 's#^(https://github\.com/|git@github\.com:)([^/]+/[^/]+)$#\2#p')
slug=${slug%.git}
[ -n "$slug" ] || { echo "ci_status: origin '$url' is not a GitHub repository" >&2; exit 2; }

api="https://api.github.com/repos/$slug/actions/workflows/ci.yml/runs?head_sha=$sha&per_page=100"
curl -fsS -H "Accept: application/vnd.github+json" "$api" | node -e '
let s = "";
process.stdin.on("data", (d) => (s += d)).on("end", () => {
  const runs = JSON.parse(s).workflow_runs;
  if (runs.length === 0) {
    console.error("ci_status: no ci run for this commit (pushed? CI started?)");
    process.exit(1);
  }
  for (const r of runs) console.error(`ci_status: run ${r.id} ${r.event} ${r.status} ${r.conclusion ?? "-"}`);
  const bad = runs.filter((r) => r.status !== "completed" || r.conclusion !== "success");
  process.exit(bad.length === 0 ? 0 : 1);
});'
