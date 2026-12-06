#!/usr/bin/env bash
set -euo pipefail
umask 077

: "${PGSERVICE:?Set PGSERVICE to the direct source database service}"
: "${RESEARCH_BACKUP_DIR:?Set RESEARCH_BACKUP_DIR to the mounted independent backup destination}"
: "${RESEARCH_BACKUP_RECIPIENT:?Set RESEARCH_BACKUP_RECIPIENT to the backup public key fingerprint}"

test -d "$RESEARCH_BACKUP_DIR"
archive="$RESEARCH_BACKUP_DIR/research-db-$(date -u +%Y%m%dT%H%M%S%NZ).dump.gpg"
staged=$(mktemp "$RESEARCH_BACKUP_DIR/.research-db.XXXXXXXX")
trap 'rm -f -- "$staged"' EXIT

pg_dump --no-password --format=custom --no-owner --no-privileges |
    gpg --batch --yes --encrypt --recipient "$RESEARCH_BACKUP_RECIPIENT" --output "$staged"
mv -- "$staged" "$archive"

# Prune only published Research OS snapshots after a successful backup.
find "$RESEARCH_BACKUP_DIR" -maxdepth 1 -type f -name 'research-db-*.dump.gpg' -mmin +20160 -delete
printf '%s\n' "$archive"
