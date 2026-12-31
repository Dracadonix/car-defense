#!/usr/bin/env bash
# Replaces the database with a backup and puts its documents back. Usage: scripts/restore.sh DB_DUMP STORAGE_TAR
# Files uploaded after the backup stay on disk, encrypted and unused.
set -euo pipefail
db=${1:?Usage: scripts/restore.sh DB_DUMP STORAGE_TAR}
files=${2:?Usage: scripts/restore.sh DB_DUMP STORAGE_TAR}
[ -r "$db" ] && [ -r "$files" ] || { echo "Cannot read both backup files."; exit 1; }
read -rp "This replaces all data entered since the backup. Type RESTORE to continue: " answer
[ "$answer" = RESTORE ] || { echo "Nothing changed."; exit 1; }
docker compose stop api worker
docker compose exec -T postgres pg_restore -U dealerdefense -d dealerdefense --clean --if-exists --single-transaction < "$db"
docker compose run --rm -T --no-deps api tar -C /srv/var -xzf - < "$files"
docker compose up -d
