# Research OS hosting and storage feasibility

Reviewed December 5, 2026. Covers [issue #25](https://github.com/NeilYuan0404/knowledge-agent/issues/25)
under the [first-release spec #24](https://github.com/NeilYuan0404/knowledge-agent/issues/24).
See the [product definition](research-os-product-definition.md),
[development plan](research-os-development-plan.md), and
[hosted workspace ADR](adr/0003-hosted-research-workspace.md).

## Decision for review

**Use Render Free + Neon Free Postgres + Neon Free private Object Storage for a
synthetic rehearsal, subject to account and region checks. Start the real pilot
and accept Project records or Materials only after the hosting, isolation and
restore gates below pass.**
The $0 estimate fits published allowances and assumes an existing approved
backup destination. Render advises against production use of its Free instances.
FastAPI Cloud’s restriction on third-party benefit requires clarification for
independent invitees, and Cloud Run requires a billing account with exposure to
overages. Neon’s six-hour database history and separate file durability leave
both layers dependent on an independent backup. Exhausting Neon’s shared
transfer allowance can interrupt both live access and the ability to make a
fresh export. These are the blockers to approving free infrastructure for the
real pilot. [Render Free](https://render.com/docs/free) ·
[Neon plans](https://neon.com/docs/introduction/plans) ·
[FastAPI Cloud terms](https://fastapicloud.com/legal/terms/) ·
[Cloud Run pricing](https://cloud.google.com/run/pricing)

**Review $7/month if only hosting is the blocker, or $14.55/month with paid
database and file storage.** The $7 path is one Render Starter service plus Neon
Free for data and files, subject to terms, quota headroom and a tested independent
restore. On Render Hobby, the $14.55 estimate includes Starter ($7), the 256 MB
paid Postgres instance ($6), 1 GB of Postgres disk ($0.30), and a 5 GB persistent
disk for Material files ($1.25). Explicitly configure the 1 GB
database disk. With the default 15 GB database disk the estimate is $18.75.
Paid Postgres includes three days of point-in-time recovery on Hobby. The file
disk has daily whole-volume snapshots retained for seven days in the same region,
limits the app to one instance and introduces deployment downtime. Keep the
independent DB-and-file backup, since those recovery points can differ. Estimates
are before tax and overages. They assume an approved existing backup destination
and institutional job runner, each with $0 incremental cost. Render disk
transfer can count against the live service’s bandwidth allowance.
AI and literature services are outside these estimates. Paid selection requires
a separate decision. [Render cost breakdown](https://render.com/articles/how-much-does-cloud-application-hosting-cost-for-small-businesses) ·
[Database sizing](https://render.com/docs/blueprint-spec#disksizegb) ·
[Database recovery](https://render.com/docs/postgresql-backups) ·
[File disk limits and snapshots](https://render.com/docs/disks)

If institutional backup storage or compute is unavailable, review Cloudflare R2
Standard in a separate account and a GitHub-hosted Linux runner in a dedicated
private repository outside the live deployment account. As a sizing example,
14 daily 50 MiB dumps plus 250 MiB of baseline files and up to 25 MiB of new or
changed files per day total
about 1.36 GB. That fits R2’s included 10 GB-month and costs $0/month if backups
and restore drills also stay within the included operation counts. Beyond the
allowance, 15 GB-month would cost $0.075/month for storage, plus any operation
overages. R2 requires subscription checkout and exposes the operator to metered
charges. Budget 10 runner minutes for each of 31 daily jobs and another 10 minutes
for one restore rehearsal. The 320 minutes cost $0 within available included
usage or $1.92 at the $0.006/minute Linux 2-core rate. With R2 within its included
allowance, the combined monthly estimates are $7–$8.92 for Starter plus Neon
and $14.55–$16.47 for Starter plus Render storage, before tax, source transfer
overages and extra runs. Confirm institutional approval for the runner,
account separation, network access and actual job duration in the synthetic
rehearsal. Write encrypted backups directly to R2, keep the restore key off the
runner, and keep backup credentials and the destination independent of the live
deployment. [R2 pricing](https://developers.cloudflare.com/r2/pricing/) ·
[R2 subscription](https://developers.cloudflare.com/r2/get-started/) ·
[GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) ·
[Runner rates](https://docs.github.com/en/billing/reference/actions-runner-pricing)

## Repository inventory

Reviewed tracked code at `6d8133e`. Test coverage and deployment behavior below
come from source inspection. Local execution results are in [Verification](#verification).

| Area | Current implementation and reuse | Gap for #24 |
| --- | --- | --- |
| Authentication | FastAPI authenticates email/password, issues an HS256 bearer JWT, uses Argon2 for new password hashes and upgrades legacy bcrypt on login. The React client stores the JWT in `localStorage`. Authenticated routes reload the database user and reject inactive accounts. The only documented provisioning path bootstraps the first superuser, and public registration and user administration routes are disabled. [Auth dependency](../backend/app/api/deps.py) · [Security](../backend/app/core/security.py) · [Login](../backend/app/api/routes/login.py) · [Client](../frontend/src/main.tsx) · [README](../README.md) | Reuse the account model and protected route dependency. Specify private provisioning and recovery for two ordinary accounts, session revocation, browser session storage and operator access. The configured default token lifetime is eight days. [Settings](../backend/app/core/config.py) |
| Ownership | `/users/me` is account-scoped. The chat relay checks that a user is signed in. `owner` is a Message author label supplied by the browser. `User` is the only live SQLModel table. [Profile routes](../backend/app/api/routes/users.py) · [Chat route](../backend/app/api/routes/chat.py) · [Models](../backend/app/models.py) | Enforce owner and Project scope on the server before every record read/write, file access, search, context assembly or export. Create a separate authorized and audited operational path. |
| Conversation persistence | The browser stores Conversations and messages in origin-wide IndexedDB, synchronizes tabs and can fall back to memory. The relay accepts the message history and streams reply deltas, completion and errors. Stop and Retry already exist in the UI. [Browser store](../frontend/src/lib/conversationStore.ts) · [Reply logic](../frontend/src/lib/replies.ts) · [Chat route](../backend/app/api/routes/chat.py) | Origin-wide storage is shared across app accounts in one browser profile. The pilot requires account-scoped records across browsers and restarts, durable drafts/messages, idempotent retries and safe handling of concurrent edits. Keep historical browser records local, as specified in #24. Save user work before external calls. |
| Files and research data | The API mounts chat, login, users and utility routes. It has no upload/download, parser, private object store, Project, Material, Output, scoped export or source-backed memory. The server-side model adapter relays chat to a configured OpenAI-compatible endpoint. [API router](../backend/app/api/main.py) · [Models](../backend/app/models.py) · [Model adapter](../backend/app/model_provider.py) | Add private object storage and database metadata with parse/completeness status, file limits, outbound authorization distinct from upload, versions and exports, plus explicit deletion/recovery. |
| Database and migrations | SQLModel, psycopg and Alembic already target PostgreSQL. `DATABASE_URL` normalizes standard Postgres DSNs for psycopg. The current Alembic head removes demo items. The pre-start script upgrades to head and initializes the first account. [DB engine](../backend/app/core/db.py) · [DSN settings](../backend/app/core/config.py) · [Migration head](../backend/app/alembic/versions/6b2c9d4e8a10_remove_demo_items.py) · [Pre-start](../backend/scripts/prestart.sh) | Reuse migration tooling and verify with a supported PostgreSQL version, including a clean database and an upgrade from the existing Alembic head. Run migrations once per release with operator credentials and keep the old app schema-compatible during rollout. |
| UI | React/Vite serves a signed-in Chat with Conversation sidebar, login and account settings. The Vite build emits assets into FastAPI, supporting same-origin serving. [Protected layout](../frontend/src/routes/_layout.tsx) · [Chat screen](../frontend/src/routes/_layout/index.tsx) · [Vite config](../frontend/vite.config.ts) · [App](../backend/app/main.py) | Reuse the app shell and stream UX. Add Project navigation, Chinese-default workspace, a Material view and an adjacent Output editor with revision and review controls. |
| Tests | Pytest exercises authentication, private endpoints and provider stream errors, timeout and stop with controlled behavior. Playwright covers login, local Conversation persistence, tab behavior, Stop, retry and provider failure with a fake provider in CI. [Private routes](../backend/tests/api/routes/test_private_surface.py) · [Chat integration tests](../backend/tests/api/routes/test_chat.py) · [Conversation tests](../frontend/tests/conversations.spec.ts) · [Reply tests](../frontend/tests/replyControl.spec.ts) · [Pytest CI](../.github/workflows/test-backend.yml) · [Playwright CI](../.github/workflows/playwright.yml) | Reuse authenticated API and browser fixtures. Add two-user/two-Project isolation, Material authorization, provider-independent saves/exports, cloud restart, migration and end-to-end restore coverage. |
| Deployment | The existing workflow bundles the frontend, migrates external PostgreSQL and calls FastAPI Cloud. The Docker alternative builds from repo root using Bun and Python 3.14 and serves the bundle and API together. Compose supplies Traefik and a Postgres 18 volume. The Docker image defaults to four workers. The current health route only returns true. [FastAPI workflow](../.github/workflows/deploy.yml) · [Image](../backend/Dockerfile) · [Compose](../compose.yml) · [Health route](../backend/app/api/routes/utils.py) | Preserve the same-origin build. Start the feasibility rehearsal with one process, a small connection pool and bounded parsing. Test host binding, SSE and a DB readiness probe separately from process liveness. Keep deploys, migrations and credentials isolated from any existing database. |

## Provider comparison

Prices and quotas are USD and were checked against the linked primary sources on
December 5, 2026. The figures are published limits and prices. Account balances,
region availability, actual application performance, provider commitments and
restore results require separate evidence.

| Layer and candidate | Documented behavior | Feasibility |
| --- | --- | --- |
| **FastAPI Cloud Hobby** | $0 without a credit card. Three apps and one cloud team member. Nano is 0.1 CPU/500 MiB, scales to zero and can scale to three replicas. Team allowance is 180 Nano replica-hours, 5 GB outbound and 500 build minutes per billing period. Logs and metrics are retained for one day. The existing workflow fits and uses external Postgres. [Plans](https://fastapicloud.com/pricing/) · [Usage accounting](https://fastapicloud.com/docs/team-management/billing/usage-based-billing/) · [Deployment behavior](https://fastapicloud.com/docs/builds-and-deployments/how-it-works/) | Internal synthetic evaluation only pending clarification of the terms for the external pilot. The team member limit refers to operators. Measure the first request after idle, request/stream behavior, file transfer and quota response. Keep application data out of container storage. [Terms](https://fastapicloud.com/legal/terms/) · [Status](https://fastapicloud.instatus.com/) |
| **Render Free web service** | Native Python or Docker and automatic HTTPS with a provider URL. 0.1 CPU/512 MB. Idles after 15 minutes, with about a one-minute documented wake. Shares 750 free running hours per workspace/month, 5 GB public outbound and 500 included build minutes on Hobby. Hobby logs are retained for seven days. The Free instance has an ephemeral filesystem. With no payment method, reaching bandwidth limits can suspend services and exhausting build minutes stops new builds. High service-initiated traffic can also trigger suspension. [Web service](https://render.com/docs/web-services) · [Free limits](https://render.com/docs/free) · [Instance sizes](https://render.com/docs/compute-plans) · [Bandwidth](https://render.com/docs/outbound-bandwidth) · [Build pipeline](https://render.com/docs/build-pipeline) · [Log retention](https://render.com/docs/logging#retention-period) | Suitable for private synthetic testing. Render advises against production use of Free instances. Starter avoids idle spin-down at $7/month, with 0.5 CPU/512 MB. If a bounded parser workload still needs more memory, the 1 CPU/2 GB Standard instance is $25/month. [Starter and Standard rates](https://render.com/articles/set-up-self-hosted-github-actions-runners-on-render) · [Terms](https://render.com/terms) · [Status](https://status.render.com/) |
| **Cloud Run request-based** | Docker service with a default configuration that can scale to zero. The published monthly billing-account allowances include 2 million requests, 180,000 vCPU-seconds and 360,000 GiB-seconds valued at the Iowa request-based rates. Writable local files are memory-backed. Configure and test request timeout for streaming. Build, image registry, logs and outbound traffic have separate pricing. Default application log retention is 30 days. [Pricing](https://cloud.google.com/run/pricing) · [Free Tier billing](https://cloud.google.com/free/docs/free-cloud-features) · [Container contract](https://docs.cloud.google.com/run/docs/container-contract) · [Request timeout](https://docs.cloud.google.com/run/docs/configuring/request-timeout) · [Log retention](https://docs.cloud.google.com/logging/docs/store-log-entries#default-bucket) | Technically fits a stateless API with external data stores. Active billing and metered usage require separate approval, including ancillary services. [Google Cloud terms](https://cloud.google.com/terms) · [Service SLA](https://cloud.google.com/run/sla) · [Status](https://status.cloud.google.com/) |
| **Neon Free Postgres** | $0. 1 GB per project and 20 GB aggregate Postgres storage, 100 CU-hours per project per month, and automatic suspension after five minutes idle. Each project’s 5 GB monthly public outbound is shared by Postgres, Object Storage and Neon Functions. Six hours of Postgres restore history subject to 1 GB of changes, one manual snapshot, one day of monitoring history and no scheduled managed backups. Use direct TLS SQL connections for portable logical dumps. [Current plans, December 1, 2026](https://neon.com/docs/introduction/plans) · [Database durability](https://neon.com/storage) · [Postgres export](https://www.postgresql.org/docs/18/app-pgdump.html) | Best fit for the synthetic baseline. The storage cap prevents writes that would grow storage. Compute or outbound exhaustion can suspend the database and block `pg_dump` until the next period or an upgrade. Outbound exhaustion also restricts live file access. Neon lists an uptime SLA on Scale. [Plans and limit behavior](https://neon.com/docs/introduction/plans) · [Status](https://neon.com/docs/introduction/status) |
| **Supabase Free Postgres and Storage** | $0. 500 MB database, 1 GB of files, 50 MB maximum per file, 5 GB uncached and 5 GB cached egress, two active projects. Low activity over seven days can pause a project, requiring Dashboard restore. The September 22, 2026 guide gives one year for dashboard resume. Free has one day of API and database logs and no uptime SLA. Free operators can make their own logical DB export. Supabase’s database backups exclude Storage object bytes. Private buckets support controlled downloads and S3 clients can copy objects independently. [Pricing](https://supabase.com/pricing) · [Pausing](https://supabase.com/docs/guides/platform/free-project-pausing) · [File limits](https://supabase.com/docs/guides/storage/uploads/file-limits) · [Backups](https://supabase.com/docs/guides/platform/backups) · [Private buckets](https://supabase.com/docs/guides/storage/buckets/fundamentals) · [S3 compatibility](https://supabase.com/docs/guides/storage/s3/compatibility) | Smaller free limits and a manual recovery step after inactivity hinder resumption after a gap. Pro from $25 removes inactivity pauses and adds seven daily DB backups, with 8 GB DB disk, 100 GB files and 250 GB uncached and 250 GB cached egress included. Restore object bytes separately. [Terms](https://supabase.com/terms) · [Status](https://status.supabase.com/) |
| **Render Free Postgres** | 1 GB, expires after 30 days. After a 14-day paid-upgrade grace period Render deletes the expired database. Free has no managed backup/restore. An external logical dump is possible while access remains available. [Free Postgres lifecycle](https://render.com/docs/free#free-render-postgres) · [Recovery and exports](https://render.com/docs/postgresql-backups) | The fixed expiry prevents dependable continuity across pilot sessions and ordinary gaps. |
| **Neon Free Object Storage** | $0, 5 GB per project, private S3-compatible buckets with branch-scoped server credentials, branch inheritance at fork and standard SDK/CLI access. Stored in the project’s region without cross-region copies. The shared 5 GB outbound cap applies. The one-request upload limit is 5 GiB, or 10 GiB with multipart. S3 versioning and lifecycle settings are unenforced. [Object Storage regions and limits](https://neon.com/docs/storage/overview) · [Bucket recovery](https://neon.com/docs/storage/buckets#bucket-branching) · [S3 operations](https://neon.com/docs/storage/s3-compatibility) · [Plans](https://neon.com/docs/introduction/plans) | Suitable for synthetic uploads and compatible with FastAPI via boto3. Copy immutable object keys independently. A provider branch or database snapshot lives within the same account and failure domain. Include files in restore tests and avoid relying on DB point-in-time restore for file bytes. |
| **Cloudflare R2 Standard** | 10 GB-month, 1 million Class A and 10 million Class B operations included monthly. Direct R2 egress is free. Additional storage is $0.015/GB-month, Class A $4.50/million and Class B $0.36/million. R2 requires a subscription checkout and meters overages. It provides private S3 access, replication across data centers within a geographic region and bucket-lock options. [Pricing](https://developers.cloudflare.com/r2/pricing/) · [Subscription](https://developers.cloudflare.com/r2/get-started/) · [Durability](https://developers.cloudflare.com/r2/reference/durability/) · [Bucket locks](https://developers.cloudflare.com/r2/buckets/bucket-locks/) | Useful if file traffic needs separation from Neon’s DB quota. Use S3 exports to back up files or restore a bucket independently. Keep a copy outside the live account to recover from accidental deletion or account loss. Approve billing exposure before activation. [Terms](https://www.cloudflare.com/terms/) · [Status](https://www.cloudflarestatus.com/) |

### Data and account conditions

- FastAPI Cloud’s current terms limit the platform to the customer’s own
  internal use and exclude use for the benefit of third parties. If the invited
  researchers are independent of the platform operator, obtain explicit
  confirmation of scope before using FastAPI Cloud for the pilot. The Pro pricing
  page does not change that condition. [Terms](https://fastapicloud.com/legal/terms/) ·
  [Privacy](https://fastapicloud.com/legal/privacy-policy/)
- Keep both researchers in the app’s account system. Give neither researcher a
  cloud account, database credentials, storage API credentials, or a control
  plane role. Confirm the chosen operator’s account and region eligibility,
  applicable data handling terms, retention, processing and transfer rules,
  and institutional authority for private protocols and unpublished research
  before enrollment. Neon’s product schedule incorporates Databricks’ master
  agreement, which describes use for the customer’s or its affiliate’s business
  purposes. Supabase limits use to authorized users and internal business
  purposes. Confirm how those terms apply when the researchers use only the
  app and its operator uses the infrastructure.
  [Neon product schedule](https://neon.com/platform-terms) ·
  [Databricks agreement](https://www.databricks.com/legal/mcsa) ·
  [Render terms](https://render.com/terms) · [Supabase terms](https://supabase.com/terms)
- Exclude patient-level data, including de-identified rows, from intake, chat,
  telemetry, backups and outbound requests. Render’s standard terms restrict
  sensitive data including PHI. Neon lists HIPAA support as a paid Scale add-on,
  and Supabase requires a BAA and HIPAA add-on for PHI. The compared pilot
  configurations have no PHI approval. Keep request bodies, tokens, material
  content and filenames out of operational logs. Confirm provider-side deletion
  and backup retention for the selected account before publishing the policy.
  [Render terms](https://render.com/terms) · [Render HIPAA](https://render.com/docs/hipaa-compliance) ·
  [Neon compliance by plan](https://neon.com/docs/introduction/plans#compliance-and-security) ·
  [Supabase HIPAA](https://supabase.com/docs/guides/security/hipaa-compliance)

## Planned synthetic deployment and quota rehearsal

1. Use one Render Free Docker web service building `backend/Dockerfile` from the repository root
   and serving the React bundle and FastAPI from the same HTTPS origin. Ohio is
   a documented common region for Render and Neon Object Storage. Confirm that
   this region works for the actual users and institution. A cloud project is
   a deployment boundary. The app’s Projects still require their own
   account and Project authorization on each request.
   [Render regions](https://render.com/docs/regions) ·
   [Neon product availability](https://neon.com/docs/introduction/regions#product-availability)
2. Provision one synthetic Neon project with PostgreSQL 18 if available in the
   chosen region, plus a private bucket. Use a limited application database role,
   an operator-only migration connection and server-held storage credentials.
   Neon credentials cover the whole branch, so authorize each file operation in
   the app. Use a separate read-only storage credential for off-host backup.
   Bind one app process to `0.0.0.0:$PORT`. Run Alembic from an authorized
   operator or CI connection before release. Render Free does not provide a
   pre-deploy command. Confirm that the DB wakes cleanly and that the frontend
   entry points and the SSE stream work from the intended networks.
   [Render service setup](https://render.com/docs/web-services) · [Docker configuration](https://render.com/docs/docker#building-from-a-dockerfile) ·
   [Render deploy steps](https://render.com/docs/deploys) ·
   [Neon DB connection](https://neon.com/docs/connect/connect-from-any-app) ·
   [Neon storage credential scopes](https://neon.com/docs/storage/authentication)
3. Design uploads for small research documents. Store opaque, immutable keys and
   checksums in Project-scoped DB records. Stream bounded transfers and check
   ownership before serving files or issuing any short-lived download URL.
   Prefer an authenticated download path during the pilot so a soft deletion
   can immediately revoke access at the app. Use pending and committed upload
   states so a failed transfer can be retried without duplicating records.
   Retain explicit parse status. Stop accepting new writes when their success
   cannot be confirmed. Treat local files as transient staging.
4. Use proposed synthetic ceilings of 10 MiB per file, 250 MiB of current
   project files across the two accounts and a 50 MiB source egress budget per
   logical database dump. Budget from measured provider transfer, since the
   compressed archive size can understate database egress. A 31-day month of
   50 MiB nightly transfers would use about 1.63 GB of the 5 GB Neon cap before
   regular use. A one-time 250 MiB object copy adds about
   0.26 GB. Copying another 25 MiB per day adds about 0.81 GB per 31-day month.
   Copy new and changed objects incrementally, and meter restore drills,
   parsing, DB query results, downloads, staging cleanup and exports as well.
   These are test assumptions. The product owner still needs to confirm
   representative file sizes, volume and access patterns. If projected usage
   exceeds 70% of an external quota, pause ingestion or other quota-heavy work
   while preserving headroom for existing reads, edits, backups and exports.
   Record actual compute-hours, storage, bandwidth and first-request latency.
5. Simulate model or literature search failure using controlled responses.
   A model/search failure should leave saved Projects available for viewing,
   editing and export. A web, DB or storage outage can prevent these operations,
   even if the records still exist. During infrastructure failure, surface the
   outage and the last confirmed save. Avoid caching private data across accounts
   or acknowledging uncommitted writes. Use alerts from a monitor outside
   the serving host, check the applicable provider status, and preserve
   independent exports. Avoid keeping a free service awake through health probes.

## Backups, deletion and restore

**Seven-day recovery for a user deletion is an application rule.** At deletion,
record a tombstone and expiry, remove the item from new AI context, bar normal
access and mark retained citations. Restore access only after the authorized
Researcher requests recovery inside the window. At expiry, purge the online copies and derived
material, retain the minimum IDs required to enforce purges and show citation
markers, and expire backup copies on the separately disclosed schedule. Keep a
separately recoverable journal of deletion, authorized recovery and purge events
outside the live provider account. Require a durable journal entry before
confirming each lifecycle change. Record a journal checkpoint with each backup,
then verify that all events through the independent journal's last durable
checkpoint are present and replay them before exposing restored records. Keep
restored records isolated if the journal is unavailable or its completeness
cannot be verified. Include expiry and temporary copy cleanup in
the retention test. State how provider snapshots, branches and logs age out.
Data already sent to a model or search service is subject to that provider’s
terms and retention.

**Disaster recovery requires both database and file bytes.** Assign an operator
and use a managed, encrypted backup destination outside the live provider account,
such as an existing approved institutional backup volume. Schedule a daily
logical DB dump using the direct PostgreSQL endpoint and an incremental copy of
immutable object keys. Use one consistent DB snapshot for both the dump and the
file inventory. Include the Alembic revision, timestamp, and each referenced
object’s key, size and SHA-256 in the manifest. Prevent the expiry job from
removing file versions needed by an in-progress capture. Validate every reference
before marking the set complete, then remove unreferenced backup bytes when the
last retained set expires. Keep the decryption key separately and limit access to
the backup and incident operators. Alert on late or incomplete runs.
Test the available backup destination and account access before relying on a $0
or $7 configuration. Consider a 14-day rolling backup window and daily capture
as starting assumptions for review, with a 24-hour recovery point target and
a measured restore time. The team must accept or tighten those targets before
real uploads. [Postgres dump](https://www.postgresql.org/docs/18/app-pgdump.html) ·
[Postgres restore](https://www.postgresql.org/docs/18/app-pgrestore.html)

For the Render disk fallback, the outside runner takes the same DB snapshot and
manifest, then copies the referenced immutable files from the running service’s
mounted volume over SSH/SFTP. Restrict and audit that operator access. Render
disks can only be accessed by the mounted service at runtime. Store the files
with the same encrypted backup set, then rehearse copying them into a fresh
service’s mounted disk with new credentials. Verify unattended runner access,
transfer headroom and job duration before depending on this option. The hosted
runner estimate above assumes restricted SSH/SFTP access can be established and
approved. [Render disk transfer and runtime limits](https://render.com/docs/disks#transferring-files)

**Run and record a synthetic restore before accepting real data.** Use generated
test users, two Projects per user, synthetic PDF/DOCX/Markdown/R files, two output
revisions, a partial parser result, one recoverable deletion and one expired
deletion. Delete a Material after the snapshot and before simulating loss of
access to the live account. Record the snapshot identifier, manifests, elapsed
time, newest recovered commit and missing records, if any. Recover the encrypted
backup and the independent journal without live account access. Restore to an
empty isolated PostgreSQL instance and a fresh private bucket or mounted service
disk with different credentials. Rehearse a missing or stale journal and verify
that the restored workspace stays inaccessible. With the complete journal
replayed, verify that the post-snapshot deletion still blocks access and new AI
context and that retained Citations show the deletion marker. Verify the restore
through the browser and API, including fresh login, owner and Project isolation,
file hashes and counts, output revisions and exports, and recoverable versus
purged objects with correct citation markers. Test application restart/redeploy,
migration, a stopped stream and an interrupted upload or failed backup. Turn the
restored environment off and expire its test copies when the drill ends. This
infrastructure backup supports operator recovery. Researcher-facing Word,
Markdown, R, BibTeX and Project exports need their own acceptance checks.

## Verification

- **Completed locally.** Applied the six existing Alembic migrations to an empty,
  disposable PostgreSQL 16.15 cluster, bootstrapped one synthetic account, and
  ran `pg_dump` and `pg_restore --exit-on-error` into a separate empty database.
  Both databases reported revision `6b2c9d4e8a10` and one user. All 50 existing
  backend tests passed against the source database with a fake model provider.
  All 39 Playwright checks passed against a disposable local database, the built
  frontend and the same fake provider.
- **Deferred to the architecture and deployment gates.** A production-version
  database, cloud cold starts and restart behavior, two-user
  Project isolation, volume and quota measurements, and a full records-and-files
  restore with deletion recovery. The local database check covered the current
  account schema. No cloud accounts were provisioned for this review.

## Remaining before a pilot decision

- Confirm that the intended host and region suit both researchers’ networks and
  the operator’s account terms, including external hosted use, data handling,
  operator access/control and billing eligibility. Confirm actual service limits
  and the independent backup destination.
- Measure cold startup and login after idle, two simultaneous SSE connections,
  representative parsing on 512 MB, throttling and degraded behavior. Record a
  full successful DB-and-file restore from synthetic data before using real
  Projects. Verify user and Project access, backup expiry and online purge.
- If Render Free’s guidance keeps it as a rehearsal service, review the $7 path
  for hosted use. If Neon’s shared hard limits, recovery needs or terms block
  that path, review the $14.55 Render storage option. With either configuration,
  Render egress above 5 GB/month is billed at $0.15/GB and build overages can
  also apply. With Standard for more memory, the totals are $25 and $32.55/month
  before overages at the same storage sizes.
  [Render bandwidth](https://render.com/docs/outbound-bandwidth) ·
  [Build charges](https://render.com/docs/build-pipeline) ·
  [Render instance pricing](https://render.com/articles/set-up-self-hosted-github-actions-runners-on-render) ·
  [Render storage rates](https://render.com/articles/how-much-does-cloud-application-hosting-cost-for-small-businesses)
- Review the concrete application architecture under the next planning gate.
  The [AI and literature feasibility review](research-os-model-literature-feasibility.md)
  covers those providers. The storage rehearsal can exercise their outages
  with test doubles.
