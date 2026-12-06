# Research OS synthetic rehearsal

Use two synthetic Researcher accounts and synthetic questions and messages. The workspace saves the initial Conversation and follow-up messages in PostgreSQL. This slice has no Material upload or external model dispatch.

## Deploy and enroll

1. Set up a synthetic Neon PostgreSQL database in the approved account and region. Keep the database independent of the application filesystem.
2. Use the repository root as the build context for [the Render Free blueprint](../render.yaml). Set `DATABASE_URL` to the Neon connection URL with TLS and `FRONTEND_HOST` to the exact HTTPS origin of the service. Start with an empty database. The container applies Alembic migrations when it starts.
3. From a named operator environment, use the same code revision and set the database connection and required backend settings through the environment. Run these commands with `backend/` as the working directory.

   ```sh
   uv run python -m app.research.operator invite synthetic-a@example.com --operator "$RESEARCH_OPERATOR"
   uv run python -m app.research.operator invite synthetic-b@example.com --operator "$RESEARCH_OPERATOR"
   ```

4. Privately deliver each Researcher the appropriate `/workspace#invite=<token>` URL and their assigned email. The token is shown once, expires after 24 hours, and is consumed upon enrollment. Keep command output out of operator logs. Researchers choose a password and then sign in using the invited address.
5. Create two Projects per Researcher. Record a follow-up message, copy the selected Project URL, and open it in a fresh browser profile. Sign in as the owner and verify the original question and follow-up. Sign in as the second Researcher and verify the URL is denied. The [Playwright scenario](../frontend/tests/research.spec.ts) runs this flow with synthetic accounts.

Use `reset <email>` to revoke existing sessions and issue a replacement invitation for that account. Use `disable <email>` to revoke sessions and invalidate any outstanding invitation. Both take `--operator` and record the actor, subject, action, and time. The hosted mode uses the Research OS session cookie and disables the legacy Chat and account API routes. Use production settings and HTTPS for rehearsal on Render.

## Take daily backups

Schedule `scripts/backup-research-db.sh` daily on the approved independent runner. The target is at most 24 hours of lost writes. Check the exit status and alert when the most recent successful backup is over 24 hours old. The script prunes snapshots older than 14 days after a successful backup.

- Configure `PGSERVICE` and `PGSERVICEFILE` for a direct, TLS-protected Neon connection. Store credentials in a protected libpq password file or the runner's secret store. Use PostgreSQL client tools at least as recent as the source server.
- Mount the approved independent encrypted storage as `RESEARCH_BACKUP_DIR`. Give this database its own directory. Verify the mount and runner permissions before scheduling the job.
- Import the backup public key into the runner's GPG keyring, verify its fingerprint, and set `RESEARCH_BACKUP_RECIPIENT` to that fingerprint. Keep its private key in the separately authorized recovery environment. The backup streams a consistent PostgreSQL snapshot into encrypted storage.

## Restore and verify

1. Start the recovery timer. Retrieve a snapshot from the independent destination without relying on access to the live database account.
2. Create an empty database under the isolated recovery account. Keep application traffic disconnected. Set `PGSERVICE` to that isolated target and `RESEARCH_RESTORE_SCRATCH` to encrypted or memory-backed scratch space. Run `scripts/restore-research-db.sh /path/to/research-db-…dump.gpg` from the named recovery environment with access to the private key. The script validates encrypted archive integrity, restores the database, and invalidates restored sessions, invitations, and active Researcher credentials before traffic is enabled. Keep a failed restore isolated and begin a new attempt against a fresh target.
3. Use the same deployment revision and restore database for an isolated rehearsal app. Confirm old sessions and passwords fail. Reset only the two confirmed Researcher accounts, enroll again, and verify each can read their own saved Projects and exact messages and cannot read or write the other's records. Record the snapshot age and elapsed recovery time.
4. Keep the rehearsal isolated. Real pilot intake remains gated on the approved storage, recovery, operator, and release checks in the [approved architecture plan](https://github.com/NeilYuan0404/knowledge-agent/issues/27). File backup, deletion-journal replay, and restore after deletion become applicable when their corresponding features are added.

[Render Blueprint reference](https://render.com/docs/blueprint-spec) · [Neon PostgreSQL backup guidance](https://neon.com/faqs)
