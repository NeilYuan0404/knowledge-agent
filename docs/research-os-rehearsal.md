# Research OS synthetic rehearsal

Use two synthetic Researcher accounts and synthetic questions and messages. The workspace saves the initial Conversation and follow-up messages in PostgreSQL. This slice has no Material upload or external model dispatch.

## Deploy and enroll

1. Set up a synthetic Neon PostgreSQL database in the approved account and region. Keep the database independent of the application filesystem.
2. Use the repository root as the build context for [the Render Free blueprint](../render.yaml). Set `DATABASE_URL` to the Neon connection URL with TLS and `FRONTEND_HOST` to the exact HTTPS origin of the service. Start with an empty database. The container applies Alembic migrations when it starts.
3. After migration, have a database administrator create a named, restricted PostgreSQL login for each operator. From the repository root, run `psql -v research_operator="$RESEARCH_OPERATOR_LOGIN" -f scripts/grant-research-operator.sql` against the synthetic database as the table owner. Give the login only the provisioning grants in that script. Use a private operator environment on the same app revision. Set both `RESEARCH_OPERATOR_DATABASE_URL` and the required `DATABASE_URL` setting to that restricted login's connection URL. Supply the remaining backend settings for the CLI environment. The CLI records the authenticated database login for each action. Use `backend/` as the working directory.

   ```sh
   uv run python -m app.research.operator_cli invite synthetic-a@example.com
   uv run python -m app.research.operator_cli invite synthetic-b@example.com
   ```

4. Privately deliver each Researcher the appropriate `/workspace#invite=<token>` URL and their assigned email. The token is shown once, expires after 24 hours, and is consumed upon enrollment. Keep command output out of operator logs. Researchers choose a password and then sign in using the invited address.
5. Create two Projects per Researcher. Record a follow-up message, copy the selected Project URL, and open it in a fresh browser profile. Sign in as the owner and verify the original question and follow-up. Sign in as the second Researcher and verify the URL is denied. The [Playwright scenario](../frontend/tests/research.spec.ts) runs this flow with synthetic accounts.

Use `reset <email>` to revoke existing sessions and issue a replacement invitation for that account. Use `disable <email>` to revoke sessions and invalidate any outstanding invitation. Both record the actor, subject, action, and time. The hosted mode uses the Research OS session cookie and disables the legacy Chat and account API routes. Use production settings and HTTPS for rehearsal on Render.

## Take daily backups

Schedule `scripts/backup-research-db.sh` daily on the approved independent runner. The target is at most 24 hours of lost writes. Check the exit status and alert when the most recent successful backup is over 24 hours old. The script prunes snapshots older than 14 days after a successful backup.

- Configure `PGSERVICE` and `PGSERVICEFILE` for a direct, TLS-protected Neon connection. Store credentials in a protected libpq password file or the runner's secret store. Use PostgreSQL client tools at least as recent as the source server.
- Set `RESEARCH_BACKUP_MOUNT` to the approved independent storage mount point and `RESEARCH_BACKUP_DIR` to this database's directory on it. The runner verifies the mount before writing.
- Import the backup public key into the runner's GPG keyring, verify its fingerprint, and set `RESEARCH_BACKUP_RECIPIENT` to that fingerprint. Keep its private key in the separately authorized recovery environment. The backup streams a consistent PostgreSQL snapshot into encrypted storage.

## Restore and verify

1. Start the recovery timer. Retrieve a snapshot from the independent destination without relying on access to the live database account.
2. Create an empty database under the isolated recovery account. Keep application traffic disconnected. Set `PGSERVICE` to that isolated target and `RESEARCH_RESTORE_SCRATCH` to encrypted or memory-backed scratch space. Run `scripts/restore-research-db.sh /path/to/research-db-…dump.gpg` from the named recovery environment with access to the private key. The script validates encrypted archive integrity, restores the database, and invalidates restored sessions, invitations, and active Researcher credentials before traffic is enabled. Keep a failed restore isolated and begin a new attempt against a fresh target.
3. Use the same deployment revision and restore database for an isolated rehearsal app. Confirm old sessions and passwords fail. Reset only the two confirmed Researcher accounts, enroll again, and verify each can read their own saved Projects and exact messages and cannot read or write the other's records. Record the snapshot age and elapsed recovery time.
4. Keep the rehearsal isolated. Real pilot intake remains gated on the approved storage, recovery, operator, and release checks in the [approved architecture plan](https://github.com/NeilYuan0404/knowledge-agent/issues/27). File backup, deletion-journal replay, and restore after deletion become applicable when their corresponding features are added.

## Local rehearsal evidence

The production-mode app ran over local HTTPS against PostgreSQL 16. Both synthetic Researchers created two Projects, switched between them, saved messages, and reopened the saved Conversation in a fresh browser profile. The provisioning role issued invitations and could not query Project messages.

The recovery run used an encrypted snapshot on a separate local mount and restored into a fresh database. The snapshot was less than a second old and recovery plus API checks took about 5.5 seconds. Exact Conversation records were recovered for all four Projects. Both owners could read their own Conversations, old passwords and session cookies were rejected, and cross-account reads and writes were denied. The backup runner rejected a missing mount and pruned a synthetic snapshot older than 14 days.

## Hosted workspace and local recovery rehearsal

On December 6, 2026, Render Free deployed `8f858aa` against a dedicated Neon
PostgreSQL 18 database. The health endpoint returned 200 and Alembic stopped at
revision `0a86cbe6d28f`. The first deploy failed because Render treated the quoted
shell script in `dockerCommand` as a single command name. The second deploy used
the shell command format in the [Render Docker documentation](https://render.com/docs/docker#building-from-a-dockerfile).

Two synthetic Researchers enrolled using a restricted provisioning role that could
not read Project messages. They created two Projects each, saved eight messages
in total, and reopened their Conversations from fresh browser contexts over HTTPS.
The API denied unauthenticated Project access and rejected reads and writes with
another account’s records or a Conversation ID from a different Project.

An encrypted snapshot of the Neon rehearsal database was restored into a fresh,
isolated PostgreSQL 18 container on the operator’s computer. The restored app
rejected the old session cookies and passwords. After each account re-enrolled,
its two Projects and all four exact messages were readable. Cross-account reads
and writes continued to be denied. The snapshot was at most 29 seconds old at
restore start. Restore and verification took about six seconds after the target
database was ready.

This rehearsal exercises the first backup path for #28. The independent daily
backup job and a timed recovery in the approved isolated cloud account remain
open for [hosted recovery verification](https://github.com/NeilYuan0404/knowledge-agent/issues/37)
before real Researcher Materials are accepted.

[Render Blueprint reference](https://render.com/docs/blueprint-spec) · [Neon PostgreSQL backup guidance](https://neon.com/faqs)
