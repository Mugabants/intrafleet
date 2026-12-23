#!/bin/bash
# Daily backup of both databases (the app's and Traccar's). Install and restore steps: docs/DEPLOY.md.
# Each backup is a folder named by UTC time. It only gets that name once both dumps are complete and
# readable, and older backups are only removed after a new one has succeeded.
set -euo pipefail
umask 077

DIR="${BACKUP_DIR:-/var/backups/intrafleet}"
KEEP="${BACKUP_KEEP:-14}"
DB="${BACKUP_DB_CONTAINER:-intrafleet-db-1}"

exec 9>"$DIR/.lock"
flock -n 9 || { echo "$(date -u +%FT%TZ) skipped: another backup is running"; exit 0; }

name="$(date -u +%Y-%m-%d_%H%M%S)"
tmp="$DIR/.partial"
trap 'rm -rf "$tmp"; echo "$(date -u +%FT%TZ) FAILED"' ERR
rm -rf "$tmp"
mkdir "$tmp"

for db in intrafleet traccar; do
  docker exec "$DB" pg_dump -U intrafleet -Fc "$db" > "$tmp/$db.dump"
  docker exec -i "$DB" pg_restore --list < "$tmp/$db.dump" | grep -c 'TABLE DATA' > /dev/null  # not -q: it stops early and fails the pipe
done
(cd "$tmp" && sha256sum -- *.dump > SHA256SUMS)
sync
mv "$tmp" "$DIR/$name"

find "$DIR" -mindepth 1 -maxdepth 1 -type d -name '20??-??-??_??????' | sort -r | tail -n "+$((KEEP + 1))" | xargs -r rm -rf --
echo "$(date -u +%FT%TZ) ok $name $(du -sh "$DIR/$name" | cut -f1)"
