#!/usr/bin/env bash
# Sauvegarde PostgreSQL quotidienne (pg_dump, format custom), rétention 14 jours.
# Restauration : pg_restore --clean --if-exists -d coqoriko <fichier>.dump
set -euo pipefail
DEST=${BACKUP_DIR:-/var/backups/coqoriko}
mkdir -p "$DEST"
f="$DEST/coqoriko-$(date +%Y%m%d-%H%M).dump"
pg_dump -Fc -d "${PGDATABASE:-coqoriko}" -f "$f"
find "$DEST" -name 'coqoriko-*.dump' -mtime +14 -delete
echo "$f"
