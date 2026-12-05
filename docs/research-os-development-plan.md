# Research OS Development Plan

Status: planning gates revised on 2026-12-05 after product confirmation. This is
not an approved implementation architecture or authorization to begin migrations.
[The product definition](research-os-product-definition.md) controls scope.

## Why the previous plan changed

The previous proposal assumed a single-user, local-first installation, no active
literature search, six navigation modules, and mandatory weekly reporting. Product
discovery selected a hosted website for multiple independent researchers, active
search, a conversation workspace with editable outputs, and validation through a
complete research workflow. Its M1-M6 sequence, relational schema, deterministic
next-action ordering, and database/install choice are not approved requirements.
The old proposal remains available in version history rather than as a competing
active specification.

## Gate 1: Repository and service feasibility

Inspect the current application, applicable instructions, authentication, ownership,
file handling, migrations, UI, tests, and deployment configuration. Separate working
features from proposals. Reuse the existing stack where suitable; product approval
does not select a database, model provider, hosting vendor, or agent framework.

Verify current primary-source documentation for candidate free model APIs,
literature search sources, hosting, persistent database and file storage. Check
quotas, supported tools/structured outputs, context limits, retention and data-use
terms, accessibility, cold starts, and backup/export capability. Model access does
not automatically supply literature search or full-text access.

Deliver a comparison and recommendation with known limitations. No provider has
been verified or selected. If free options cannot support safe persistent pilot
use, surface the limitation and concrete paid alternative before any commitment.

## Gate 2: Reviewable architecture and implementation plan

Propose a hosted architecture with server-side provider credentials, invite-only
accounts, owner-scoped projects, persistent conversations, bounded project context,
source records, memory proposals and confirmations, output versions, and exports.
Define authorization of outbound materials separately from upload permissions.

Specify visible/stoppable execution of one user-initiated objective, citation
validation, parse completeness, conflict/correction handling, idempotent retries,
quota accounting, file boundaries, and persistence independent of provider success.
Define cancellation semantics without promising that already sent requests can be
recalled.

Design deletion and seven-day recovery, online purge, retained citation markers,
backup retention and purge, operational access limits and logs, and tested recovery.
Clarify what deletion can and cannot do to data already sent to external providers.
Plan Word/Markdown/R/BibTeX and portable project exports with suitable dependencies.

Deliver interface sketches, data ownership and state transitions, deployment and
recovery design, acceptance mapping, implementation slices, risks, and service
cost/limit assumptions. Obtain review of this concrete plan before application
implementation. There is no fixed deadline; staffing has not been established.

## Proposed slices for that review

These are sequencing candidates, not a replacement for architecture review:

1. Hosted persistent workspace: invite two users, create isolated projects, save
   conversations and supported files, inspect parse status and authorize AI use.
2. Research delivery: literature search with inspectable evidence, visible AI work,
   protocol/analysis-plan/R drafts, adjacent editing, and recoverable output versions.
3. Reliable continuity: confirmation proposals, source-linked memory, unknowns,
   conflicts and corrections, and accurate restoration in a new conversation.
4. Portability and operations: required exports, quotas and failure recovery,
   deletion/recovery, backup restore, and deployment readiness.
5. Real pilot: complete the full workflow with both invited researchers, including
   a gap before resumption, and record accuracy, correction effort, useful outputs,
   effort relative to current tools, and limitations.

Privacy, isolation, backup, and failure preservation apply throughout development;
they cannot be postponed until after real user material is collected. Synthetic
fixtures may support development but cannot establish pilot success.

## Verification expectations

Plan meaningful domain/integration checks for cross-user/project access, confirmation
boundaries, source validity, stale edits, output revisions, retries/quotas, material
authorization and deletion, export contents, and backup restoration. Use controlled
provider responses for failure tests and a small browser suite for the complete
workflow. Researcher review, rather than tests or model assertions, establishes
whether an output is acceptable for the research task.

Do not restore complex dependencies, standalone dashboards, weekly reporting,
collaboration, local execution, or semantic retrieval simply because the previous
plan contained them. Add scope only through explicit product decisions.
