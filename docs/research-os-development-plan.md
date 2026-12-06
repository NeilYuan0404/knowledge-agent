# Research OS Development Plan

Status: revised 2026-12-06 for the three-phase
[product definition](research-os-product-definition.md), which controls scope.

## Where things stand

- **Done:** service feasibility ([hosting](research-os-hosting-feasibility.md),
  [models and literature](research-os-model-literature-feasibility.md)), a hosted
  rehearsal ([record](research-os-rehearsal.md)), and private hosted Projects with
  invite-only accounts (#28, on `master`).
- **Built but not merged:** `codex/research-os-workflows` implements much of
  visible AI work (#29), Materials (#30), literature search (#31), Outputs (#32),
  and Decisions (#33). Review and land it before Phase 1 builds on it, so there is
  one foundation.

## Phase 1: Paper Library and cited answers

In order; each slice is independently reviewable.

1. **Spike: PDF extraction fidelity.** Extract 10 of the pilot's real PDFs and
   check body text, multi-column order, tables, section headings, page numbers,
   and reference lists. Choose the extraction approach from the result. Real PDFs
   stay outside the repository; commit only public open-access fixtures.
2. **Research: embedding model.** Compare free embedding options for Chinese and
   English biomedical text on quality, quotas, data-use terms, and whether they
   can run without an external provider. Record the choice and its limits.
3. **Papers.** Upload a PDF to a Project as a Paper with metadata, extraction
   status, and visible failures. Builds on Materials (#30) and its external AI
   authorization.
4. **Passage index.** Split Papers into Passages by section and page, embed them
   into pgvector, and rebuild the index from stored text on demand
   ([ADR-0004](adr/0004-rag-over-collected-papers.md)).
5. **Cited answers.** Answer from retrieved Passages with server-verified quotes,
   label inference, and report **No evidence in the Paper Library** for gaps.
6. **Papers from search.** Add open-access full text found through literature
   search (#31) as Papers; label metadata-only and abstract-only records.
7. **Research Log.** Record Project events and Researcher notes, with a timeline
   view.
8. **Evaluation.** A harness that runs the question set and reports retrieval
   hits, Citation support, and gap handling. The pilot's private question set is
   loaded from outside the repository; CI runs a synthetic set.
9. **Data lifecycle before real Papers.** Deletion and seven-day recovery (#36)
   and a verified backup restore including stored Papers (#37).

Exit: the pilot question set passes, and the lifecycle checks in slice 9 pass.

## Phase 2: Statistical method recommendation

1. **Research Question.** Confirm a PICO/PECO question and its design facts as a
   Decision (#33).
2. **Sample Size Calculation.** Deterministic calculations for the common designs
   (two means, two proportions, survival, correlation, logistic regression), each
   tested against reference values and exported as R code
   ([ADR-0005](adr/0005-statistics-are-computed-not-generated.md)).
3. **Resource Profile and Feasibility Assessment.**
4. **Method Recommendation.** Rule-based candidates from design facts, explained
   by the model with Citations of precedent from the Paper Library.
5. **Statistical Analysis Plan and R script** as versioned Outputs (#32).
6. **Agent decision.** Decide, from Phase 2 use, whether multi-step agent work
   adds value over the pipeline.

Exit: Phase 2 validation in the product definition.

## Phase 3

Not planned. Revisit after Phase 2 is used on real Projects; the code review
against a Statistical Analysis Plan is the leading candidate.

## Issue changes

- Revise the umbrella spec #24 to the three phases, or replace it with one spec
  per phase.
- Keep #29, #30, #31, #35, #36, #37, #38. Extend #31 with adding Papers from
  search. Move #32 and #33 to Phase 2. Defer #34 (Project Memory corrections).
- Retire the browser-chat issues superseded by ADR-0003: #4, #7, #8, #10, and
  PR #20. Keep #11, #18, and #21, which still apply.
- File new issues for Phase 1 slices 1–8 and Phase 2 slices 1–6.

## Verification expectations

Test through the authenticated API and a small browser suite, with controlled
provider responses. Cover cross-Researcher and cross-Project isolation of Papers,
Passages, and search; external AI authorization for embeddings and answers; quote
verification and rejected quotes; gap reporting; extraction failures; deletion
removing Papers from new context; index rebuilds; and Sample Size Calculations
against reference values. Researcher review, not tests, establishes whether an
answer or Output is useful for the research.
