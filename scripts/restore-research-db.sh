#!/usr/bin/env bash
set -euo pipefail
umask 077

: "${PGSERVICE:?Set PGSERVICE to an isolated, empty restore database service}"
: "${RESEARCH_RESTORE_SCRATCH:?Set RESEARCH_RESTORE_SCRATCH to an encrypted or memory-backed scratch directory}"

if [[ $# -ne 1 ]]; then
    echo "Usage: $0 <encrypted snapshot>" >&2
    exit 2
fi

staged=$(mktemp -d "$RESEARCH_RESTORE_SCRATCH/research-restore.XXXXXXXX")
trap 'rm -rf -- "$staged"' EXIT

# Verify the encrypted archive's integrity before making any database changes.
gpg --batch --decrypt --output "$staged/database.dump" -- "$1"
if [[ $(psql --no-password -XAt -c "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'") != 0 ]]; then
    echo "Restore requires an empty database." >&2
    exit 1
fi
pg_restore --no-password --single-transaction --no-owner --no-privileges --dbname="service=$PGSERVICE" "$staged/database.dump"

# The snapshot can predate a sign-out, password reset, or disabled account.
# Restore access only through fresh operator-approved enrollment.
psql --no-password -X --set=ON_ERROR_STOP=1 --single-transaction <<'SQL'
DELETE FROM researchsession;
UPDATE researchaccount SET invitation_digest = NULL, invitation_expires_at = NULL;
UPDATE "user" SET is_active = FALSE WHERE id IN (SELECT user_id FROM researchaccount);
SQL
