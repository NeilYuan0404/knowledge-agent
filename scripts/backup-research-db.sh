#!/usr/bin/env bash
set -euo pipefail
umask 077

: "${PGSERVICE:?Set PGSERVICE to the direct source database service}"
: "${RESEARCH_BACKUP_MOUNT:?Set RESEARCH_BACKUP_MOUNT to the independent storage mount point}"
: "${RESEARCH_BACKUP_DIR:?Set RESEARCH_BACKUP_DIR to the mounted independent backup destination}"
: "${RESEARCH_BACKUP_RECIPIENT:?Set RESEARCH_BACKUP_RECIPIENT to the backup public key fingerprint}"

destination=$(realpath -e -- "$RESEARCH_BACKUP_DIR")
mount=$(realpath -e -- "$RESEARCH_BACKUP_MOUNT")
cd -- "$destination"
if ! mountpoint -q -- "$mount" || [[ $(findmnt -n -o TARGET --target .) != "$mount" ]]; then
    echo "The independent backup mount is unavailable." >&2
    exit 1
fi

archive="research-db-$(date -u +%Y%m%dT%H%M%S%NZ).dump.gpg"
staged=$(mktemp ./.research-db.XXXXXXXX)
trap 'rm -f -- "$staged"' EXIT

pg_dump --no-password --format=custom --no-owner --no-privileges |
    gpg --batch --yes --encrypt --recipient "$RESEARCH_BACKUP_RECIPIENT" --output "$staged"
mv -- "$staged" "$archive"

# Prune only published Research OS snapshots after a successful backup.
find . -maxdepth 1 -type f -name 'research-db-*.dump.gpg' -mmin +20160 -delete
printf '%s/%s\n' "$destination" "$archive"
