#!/usr/bin/env bash
# Static mode's data for a Pages deploy (DESIGN 11.2): download archive.json and
# refuse it unless its SHA-256 equals the hash committed in the release commit.
# The reviewed commit decides which data goes out; the data stays out of git.
#
#   bash scripts/fetch_static_data.sh URL HASH_FILE OUT
#
# URL: the release asset (pages.yml) or a file:// URL (local check).
set -euo pipefail

if [ "$#" -ne 3 ]; then
  echo "usage: $0 URL HASH_FILE OUT" >&2
  exit 2
fi
url=$1
hash_file=$2
out=$3

fail() {
  echo "::error::$1" >&2
  rm -f "${out}"
  exit 1
}

[ -f "${hash_file}" ] || fail "${hash_file} is missing: run fanchive export-static --sha256-out and commit it"
expected=$(tr -d '[:space:]' < "${hash_file}")
case "${expected}" in
  *[!0-9a-f]*) fail "${hash_file} must hold one lower-case SHA-256 in hex (got '${expected}')" ;;
esac
[ "${#expected}" -eq 64 ] || fail "${hash_file} must hold 64 hex digits (got ${#expected})"

curl --fail --silent --show-error --location --retry 3 --output "${out}" "${url}" ||
  fail "could not download ${url}: attach archive.json to the release first"

actual=$(sha256sum "${out}" | cut -d ' ' -f 1)
[ "${actual}" = "${expected}" ] ||
  fail "archive.json SHA-256 ${actual} is not the committed ${expected}: upload the file that was exported, or export and commit again"
echo "archive.json: $(wc -c < "${out}") bytes, SHA-256 ${actual} as committed"
