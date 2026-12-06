# Research OS — Project Context

Status: three-phase plan, revised 2026-12-06. The authoritative requirements are
in [the product definition](docs/research-os-product-definition.md); sequencing is
in [the development plan](docs/research-os-development-plan.md).

## Purpose

Research OS is a hosted research copilot for medical researchers, starting with
medical students working under a tutor. They turn a vague direction into a
Research Question by reading many Papers, reshape it against the institution's
resources (above all, available patients), and then design a solid statistical
method. The product supports that path with cited evidence and verifiable
statistics, and records the Project's progress.

## Phases

1. **Paper Library and cited answers.** Collect Papers (PDF upload, then
   open-access full text from search), ask questions, and get answers whose every
   claim cites a verified verbatim quote. Report gaps instead of filling them. A
   Research Log records the Project's progress.
2. **Statistical method recommendation.** Confirm a Research Question, get
   candidate methods with cited precedent, a computed Sample Size Calculation, and
   a Feasibility Assessment against the institution's Resource Profile, leading to
   a Statistical Analysis Plan and R script. Pipeline first; agent decided later.
3. **Long-term provision, undefined.** Code review against the analysis plan,
   knowledge sharing, or data analysis tools.

## Essential boundaries

- Hosted, invite-only, two pilot Researchers; private, isolated Projects.
- Only authorized Papers and Materials go to external AI, embeddings included.
- No patient-level row data, including de-identified rows.
- No fabricated references, quotes, results, or sample sizes. Statistics are
  computed by code ([ADR-0005](docs/adr/0005-statistics-are-computed-not-generated.md)).
- Decisions need explicit confirmation; generated R is a draft the Researcher runs.
- Free services first, visible quotas, no automatic paid fallback.
- Backup with tested restore and seven-day deletion recovery before real Papers.

Chinese is the default UI and discussion language; code and formal repository
documents use English.
