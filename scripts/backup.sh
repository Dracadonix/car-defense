#!/usr/bin/env bash
# Dumps the database and the encrypted document store. Usage: scripts/backup.sh DIRECTORY
# Keep DD_ENCRYPTION_KEYS somewhere else: without it, stored documents cannot be read, and with it they can.
# Set COMPOSE_PROJECT_NAME if the stack was started under another name.
set -euo pipefail
dir=${1:?Usage: scripts/backup.sh DIRECTORY}
stamp=$(date -u +%Y%m%dT%H%M%SZ)
umask 077
mkdir -p "$dir"
# A file gets its final name only when it is complete.
docker compose exec -T postgres pg_dump -U dealerdefense -Fc dealerdefense > "$dir/db-$stamp.partial"
docker compose exec -T api tar -C /srv/var -czf - storage > "$dir/storage-$stamp.partial"
mv "$dir/db-$stamp.partial" "$dir/db-$stamp.dump"
mv "$dir/storage-$stamp.partial" "$dir/storage-$stamp.tar.gz"
echo "Wrote $dir/db-$stamp.dump and $dir/storage-$stamp.tar.gz"
