#!/usr/bin/env bash
# Fail if git tracks anything that must stay local: crawled data, .env files, cookies.
# The repo is public, so a tracked file here is a published file.
# Runs in CI on every push; run it locally with: bash scripts/check_tracked.sh
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

bad=$(git ls-files -- \
  'data/' \
  ':(glob)**/.env' \
  ':(glob)**/.env.*' \
  ':(glob)**/cookies*.txt' \
  | grep -v -E '(^|/)\.env\.example$' || true)

if [ -n "$bad" ]; then
  echo "These files must never be tracked (see CONTRIBUTING.md, 'Never commit'):" >&2
  echo "$bad" >&2
  exit 1
fi
echo "check_tracked: no data, .env or cookie files tracked"
