# Research OS — Project Context

Status: confirmed product direction, 2026-12-05; application implementation is not
authorized yet. The authoritative requirements are in
[the product definition](docs/research-os-product-definition.md).

## Purpose

Research OS is a hosted, AI-assisted research workspace for medical researchers.
Help users resume real projects accurately, find evidence, and produce useful,
researcher-reviewed outputs. Browser access without installation is the highest
priority. Each user can own multiple private, isolated projects. The product owner
is the first validator; Inclisiran is a validation case, not a product constraint.

## First-release loop

Question or materials -> project summary and unknowns -> recommended next action
-> literature evidence -> protocol/analysis-plan/R draft -> human confirmation
-> saved output and traceable memory -> accurate later resumption -> export.

Use a project conversation workspace with visible state and an adjacent versioned
output editor. Allow incomplete starting information. Chinese is the default UI
and discussion language; support English materials and output writing. Code and
formal repository documents use English.

## Essential boundaries

- AI can perform visible, stoppable multi-step work within a user-initiated goal.
  Conversations and drafts save automatically; decisions, parameters, protocol
  changes, and task completion need explicit human confirmation.
- Preserve sources, original records, corrections, superseded decisions, and output
  versions. Raise conflicts rather than silently changing research assumptions.
- External literature search is in scope; systematic-review completeness is not.
  Distinguish abstracts, full text, source claims, and inference.
- Prioritize PDF, Word, Markdown/text, and R input. No patient-level row data,
  including de-identified rows. R execution stays in the researcher's environment.
- Export Word, Markdown, R, BibTeX, and portable project records and files.
- Private, invite-only accounts; initially invite two researchers. No shared editing
  or public project links. Isolate users and projects; restrict operational access.
- Only authorized materials may go to external AI. Upload is not authorization;
  scoped context can be assembled automatically and inspected by the user.
- Start with free APIs and infrastructure; suitability is unverified. Platform
  credentials, visible quotas, explicit retries, and no automatic paid fallback.
  Preserve records and keep existing work accessible on provider failure.
- Reliable backup and restore are required. Deletion has a seven-day recovery
  window; backup retention and purge timing must be specified before pilot use.

## Validation and next step

Validate accurate resumption after a gap and lower effort to a checked output with
real research work. No fixed deadline, numeric efficiency target, or paid budget
has been established. Real-world usefulness and free-service feasibility are
unverified. No completed study, analysis, or clinical result is implied.

Defer complex project management, standalone dashboards/reports, collaboration,
local code execution, unattended jobs, external sync, and advanced retrieval
infrastructure. Inspect the repository and verify service feasibility, then present
an architecture and implementation plan for review before application work. See
[the revised planning gates](docs/research-os-development-plan.md).

This context and the product definition replace the earlier local-first,
single-user six-module proposal. Historical article-retrieval scope is not part of
the Research OS MVP.
