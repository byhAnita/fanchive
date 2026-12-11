#!/usr/bin/env bash
# Nightly database backup on the server (DESIGN 11.3, 2b-3 details).
# Crontab of the ubuntu user:  15 3 * * * /opt/fanchive/deploy/backup.sh
# Writes BACKUP_DIR/fanchive-<UTC stamp>.dump (pg_dump -Fc), keeps the KEEP newest.
# A dump is renamed into place only after pg_restore --list reads it, so a failed
# or cut-off dump never counts as one of the KEEP.
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/fanchive}"
BACKUP_DIR="${BACKUP_DIR:-$HOME/backups}"
KEEP="${KEEP:-7}"
COMPOSE="${COMPOSE:-docker compose -f docker-compose.prod.yml --env-file .env.prod}"

log() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*" >> "$BACKUP_DIR/backup.log"; }

case "$KEEP" in
  '' | *[!0-9]* | 0) echo "backup.sh: KEEP must be a whole number above 0" >&2; exit 2 ;;
esac
mkdir -p "$BACKUP_DIR"
cd "$APP_DIR"

stamp="$(date -u +%Y%m%dT%H%M%SZ)"
final="$BACKUP_DIR/fanchive-$stamp.dump"
tmp="$BACKUP_DIR/.fanchive-$stamp.dump.part"
trap 'rm -f "$tmp"' EXIT

if ! $COMPOSE exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$tmp"; then
  log "FAILED pg_dump"; exit 1
fi
if ! $COMPOSE exec -T db pg_restore --list < "$tmp" > /dev/null; then
  log "FAILED pg_restore --list could not read the dump"; exit 1
fi
mv "$tmp" "$final"

# Delete all but the KEEP newest finished dumps (names sort by time).
mapfile -t dumps < <(ls -1 "$BACKUP_DIR" | grep -E '^fanchive-[0-9]{8}T[0-9]{6}Z\.dump$' | sort)
removed=0
while [ "${#dumps[@]}" -gt "$KEEP" ]; do
  rm -f "$BACKUP_DIR/${dumps[0]}"
  dumps=("${dumps[@]:1}")
  removed=$((removed + 1))
done
log "ok $(basename "$final") $(stat -c %s "$final") bytes, kept ${#dumps[@]}, removed $removed"
