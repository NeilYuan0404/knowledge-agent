# Research OS — Confirmed Product Definition

Status: confirmed product direction, 2026-12-05. This document authorizes planning,
not application implementation. Features described here are requirements, not
claims about capabilities already implemented.

## Purpose and audience

Research OS is a hosted research workspace for medical researchers. It helps them
resume a project accurately, find supporting evidence, and advance toward
researcher-reviewed outputs. It must improve actual research delivery rather than
conversation volume or the appearance of progress.

Each researcher can own multiple independent, private projects. The product owner
is the first validator, not the only intended user. The Inclisiran real-world study
is one validation case, not a built-in protocol or a prerequisite for using the
product. Shared project editing is outside the first release.

Browser access without local installation is the highest delivery priority.
The initial pilot will invite two researchers; public registration is deferred.
The interface and conversation default to Chinese, with English and mixed-language
materials and user-selected output languages. Repository code and formal technical
documents use English; product discussion may use Chinese.

## First-release workflow and experience

1. Start with a research question, current blocker, or existing materials. A full
   protocol or complete task hierarchy is not required.
2. Propose a project summary, distinguish unknowns, and recommend a next action
   with reasons. Do not invent missing research background.
3. Search literature, inspect accessible evidence, and draft a protocol, analysis
   plan, or accompanying R script using authorized project context.
4. Let the researcher edit outputs and explicitly confirm consequential changes.
5. Preserve the work, decisions, open questions, and proposed next action.
6. Resume in a new conversation days later, with traceable context, then continue
   producing and reviewing outputs.
7. Export usable work for supervisors and the researcher's existing tools.

The primary interface is a project conversation workspace with visible project
state and an adjacent output editor. Tasks and outputs are accessible in context;
the previous six-module navigation is not a requirement. Outputs are independent,
editable artifacts with visible AI changes, preserved user edits, version history,
and restoration of earlier versions.

## AI authority and project memory

Within one user-initiated objective, AI may search, read, organize, and draft through
multiple steps without approval of every ordinary operation. Execution must be
visible and stoppable. Pause for consequential research choices, necessary missing
information, or changes outside the user's authorization. Scheduled work,
unattended long-running jobs, and multi-agent orchestration are deferred.

Save conversations and drafts automatically. Explicit human confirmation is
required for research decisions, key parameters, protocol changes, and task
completion. Batch related confirmation proposals where useful. Discussion is not
confirmation, output generation is not execution, and accepted output is not
proof of scientific validity.

Memory must distinguish confirmed information, suggestions, unresolved questions,
and superseded decisions. Summaries retain links to original messages, material
locations, and confirmation records. Unsupported recollections remain uncertain.
New evidence conflicting with a confirmed decision must surface the conflict and
its implications; replacing that decision requires confirmation and preserves
history and rationale.

Users can correct memory through ordinary conversation. Propose the correction,
identify directly linked records and outputs potentially affected, and apply the
change after confirmation. Comprehensive cross-document impact detection is not
promised in the first release.

## Materials, literature, and outputs

Prioritize PDF, Word, Markdown/plain text, and R files. Data dictionaries may be
provided in these formats. Arbitrary Excel workbooks and complex scanned-document
processing are deferred. Explicitly report parsing failures and incomplete reads.

Support protocols, literature, data dictionaries, code, and aggregate results.
Do not accept patient-level row data in the first release, including de-identified
rows. Researchers run R scripts in their own environments and can bring aggregate
results back. Never describe a generated script as run or its results as verified.

Active external literature search is required for question-focused evidence
finding and synthesis. Preserve search terms, sources, and search times. References
must be inspectable; distinguish metadata or abstract access from full-text reading
and distinguish source statements from AI inference. Do not fabricate references,
claim exhaustive coverage, or promise systematic-review search, deduplication,
and screening workflows.

Export text outputs as Word and Markdown, code as .R, and references as BibTeX.
Prioritize correct content, clear headings, tables, and references over journal
layout. Portable project export includes decisions, sources, open questions,
output files, and a readable project summary. External tool synchronization is
deferred.

## Hosting, authorization, and data lifecycle

Projects, conversations, and materials are private to their owner by default.
Enforce isolation both between users and between projects. Cross-project reuse
requires explicit selection. No public project links or shared editing initially;
users share work by deliberate export. Define and restrict any operational access
and record its use; hiding records in the UI alone is not isolation.

Users explicitly authorize which project materials external AI may use. Within
that scope, the system may assemble context without repeated per-message approval;
users can inspect the context used. Uploading a file is not permission to send it
to a model. Keep provider credentials on the server and out of exports.

Users can delete materials or projects, with a seven-day recovery window before
online copies are purged. Stop using deleted materials in new AI requests, and
mark citations in retained outputs when their source has been deleted. Define and
disclose backup retention and deletion timing with the deployment design; the
seven-day recovery window does not promise immediate removal from backups or
external providers.

## Pilot resources and reliability

The platform supplies AI access; pilot users need no personal API keys. Start with
free APIs and free hosting, database, and storage options. Provider choice, actual
free-tier availability, quotas, literature access, and data-use terms have not yet
been verified. No particular free service is assumed suitable or selected.

Set and show usage limits. On exhaustion, rate limiting, or provider failure,
preserve work, explain the status, and allow later retry. Existing project viewing,
editing, and export remain available. Do not silently reduce model quality or
switch to paid services. There is no approved recurring paid budget. If free
infrastructure cannot provide reliable persistent storage and recovery, present
the concrete limitation and cost before committing to a paid option.

Free infrastructure may impose cold starts, sleep, and storage limits; these do
not excuse data loss. Back up stored records and artifacts, and verify restoration.
No deadline is fixed; development staffing and capacity remain unspecified.

## Validation and scope discipline

Validate one complete workflow with the two pilot researchers and real projects,
including resumption after a gap and export of a researcher-reviewed output.
Compare with their existing workflow using similar tasks. Observe context accuracy,
confusion between suggestions and decisions, correction effort, useful delivery,
and overall effort. Context restoration as the leading pain point remains a
hypothesis to test; no concrete past incident was supplied during discovery.

Do not turn seven days of use, three accepted outputs, or a 30% improvement into
confirmed thresholds. Software tests cannot establish real-world usefulness or
scientific correctness. First-release blockers include data loss, cross-user or
cross-project leakage, patient-data exposure, fabricated sources or results,
unauthorized research decisions, and false completion claims.

Defer complex task dependencies, standalone progress dashboards and weekly reports,
collaboration and roles, billing, marketplace features, semantic RAG/vector stores,
knowledge graphs, manuscript automation, and comprehensive consistency checking.
No specific storage or retrieval technology is selected by this product definition.

## Document authority and next step

This definition supersedes conflicting single-user, local-first, no-search,
six-module, and mandatory-weekly-report assumptions in earlier proposals.
[PROJECT_CONTEXT.md](../PROJECT_CONTEXT.md) is the concise orientation;
[the development plan](research-os-development-plan.md) describes planning gates.
Historical article-retrieval requirements are not additional MVP requirements.

Next: inspect the existing application, validate service feasibility against current
primary sources, and produce a concrete architecture and revised implementation
plan for review. Database, model/search providers, hosting, account provisioning,
quota policy, backup mechanics, operational access, deletion mechanics, editor,
and export dependencies remain implementation decisions. Application implementation
requires review of that concrete plan.
