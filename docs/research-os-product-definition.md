# Research OS — Product Definition

Status: revised 2026-12-06 to a three-phase plan. Supersedes the single-release
definition confirmed on 2026-12-05. This document authorizes planning and Phase 1
work; features described here are requirements, not claims about capabilities
already implemented.

## Purpose and audience

Research OS is a hosted research copilot for medical researchers, starting with
medical students and junior researchers who work under a tutor. Their work follows
a recognizable path:

1. The tutor gives a general direction, which is often vague.
2. The Researcher reads many papers to turn it into an idea.
3. The idea is polished and reshaped, under constraints the Researcher does not
   control: the institution's resources, above all whether enough patients are
   available. An idea that is scientifically sound can still fail here.
4. The Researcher and tutor reshape the idea until they settle on a specific
   **Research Question**.
5. The Researcher goes back to the papers to design a solid, verifiable method,
   including the statistical analysis and its measures.
6. Throughout, the Project's process and progress are recorded.

The product supports this path in three phases. Each phase must improve actual
research work, not conversation volume or the appearance of progress.

Each Researcher owns multiple independent, private Projects. Browser access without
local installation is the highest delivery priority. The pilot is invite-only, with
two Researchers, one of them a medical student who described the workflow above.
The interface and conversation default to Chinese, with English and mixed-language
Papers and user-selected output languages. Repository code and formal technical
documents use English.

## Phase 1: Paper Library and cited answers

The Researcher collects Papers into a Project and asks questions about them. Every
claim in an answer traces to a verbatim Passage of a collected Paper. This is the
evidence foundation the later phases build on.

- **Collecting Papers.** Upload PDFs first. Then add open-access full text found
  through literature search (Europe PMC, with PubMed and Crossref for records and
  DOI checks, per [the model and literature feasibility
  note](research-os-model-literature-feasibility.md)). A Paper known only by its
  metadata or abstract is labelled as such and never cited as if read in full.
- **Reading.** Report failed and incomplete extraction per Paper, including tables
  and pages that could not be read. Prove extraction on the pilot's real PDFs
  before building on it.
- **Retrieval.** Split each Paper into Passages located by section and page, and
  retrieve them by meaning across Chinese and English. See
  [ADR-0004](adr/0004-rag-over-collected-papers.md).
- **Citations.** Each Citation carries the Paper's identity, section, page, and
  quoted text. The server checks that the quote occurs in the Paper's stored text
  before showing it; a quote that fails the check is not shown as a Citation.
  Distinguish what a Paper states from the model's inference.
- **Gaps.** When no Passage supports an answer, report **No evidence in the Paper
  Library**. Never fill a gap from model knowledge without labelling it as such.
- **Research Log.** A chronological record of the Project: Papers added, questions
  asked, Citations kept, and notes the Researcher writes. The log records events;
  it does not grade progress or produce reports.

Phase 1 is done when the pilot Researcher's evaluation questions pass (see
*Validation*).

## Phase 2: Statistical method recommendation

The Researcher confirms a Research Question and receives a recommended statistical
method with its justification, sample size, and feasibility against the
institution's resources.

- **Research Question.** Confirmed by the Researcher as a Decision, in PICO/PECO
  form, together with the design facts that drive method choice: study design,
  outcome type, independent or paired groups, repeated measures, and covariates.
- **Method Recommendation.** Candidate methods narrowed by explicit rules from
  those design facts, then explained by the model: assumptions, trade-offs, and
  precedent, with Citations of collected Papers (through Phase 1 retrieval) that
  used the method for a similar question. A recommendation without precedent or a
  cited guideline says so.
- **Sample Size Calculation.** Computed by deterministic code, never by the model.
  Inputs, method, and result are recorded, and matching R code is exported so the
  Researcher can reproduce the number. See
  [ADR-0005](adr/0005-statistics-are-computed-not-generated.md).
- **Resource Profile and Feasibility Assessment.** The Researcher records what the
  institution can provide, in aggregate only: patients per condition and period,
  existing cohorts or databases, follow-up time, equipment, and approval lead time.
  A Feasibility Assessment compares the Sample Size Calculation with the Resource
  Profile and names the blockers. It informs the Researcher and tutor; it does not
  approve a study.
- **Outputs.** The recommendation leads to a Statistical Analysis Plan and an
  accompanying R script, as editable, versioned Outputs. Generated R is a draft
  for the Researcher to run in their own environment; never describe it as run or
  its results as verified.

Whether a multi-step agent drives any of this is decided during Phase 2. The
default is a structured pipeline whose steps can later become an agent's tools.

## Phase 3: Long-term direction (not yet defined)

Phase 3 is a provision, not a commitment. Candidate directions:

- **Code review against the plan.** Check that an R or Python script implements
  the Statistical Analysis Plan, and explain the code technically. This is the
  most concrete candidate, because it builds directly on Phase 2 Outputs.
- **Knowledge sharing.** Sharing methods, code, or Paper Libraries between
  Researchers. This conflicts with the private-by-default rule below and needs its
  own product decision.
- **Data analysis tools.** Any tool that touches data conflicts with the
  patient-level data exclusion below and needs its own product decision.

Define Phase 3 only after Phase 2 has been used on real Projects.

## Boundaries for every phase

- **Privacy and isolation.** Projects, Conversations, Papers, and Materials are
  private to their owner. Enforce isolation between Researchers and between
  Projects at the server. Cross-Project reuse requires explicit selection. No
  public Project links or shared editing; users share work by deliberate export.
  Define, restrict, and record operational access.
- **External AI authorization.** Researchers choose which Papers and Materials
  external AI may receive. Uploading is not authorization. Sending Passages to an
  external embedding service counts as external AI use. Users can inspect the
  context used. Provider credentials stay on the server and out of exports.
- **No patient-level data.** Do not accept patient-level row data, including
  de-identified rows. Resource Profiles and results are aggregate only.
- **No fabrication.** No fabricated references, quotes, results, or sample sizes.
  No claims of exhaustive literature coverage or systematic-review completeness.
- **Human authority.** Explicit confirmation is required for Decisions, including
  the Research Question and the chosen method. Discussion is not confirmation, a
  generated Output is not execution, and an accepted Output is not proof of
  scientific validity.
- **Visible, stoppable AI work.** Multi-step work runs within one user-initiated
  objective, shows its progress, and can be stopped without losing saved work.
- **Free services first.** Start with free APIs and infrastructure. Show usage
  limits. On quota exhaustion or provider failure, preserve work and keep viewing,
  editing, and export available. Do not silently downgrade models or switch to
  paid services; any recurring cost needs a product decision.
- **Data lifecycle.** Back up records and stored Papers and verify a restore
  before real Papers are collected. Deleted Papers, Materials, and Projects have a
  seven-day recovery window, after which online copies are purged. Deleted Papers
  leave new AI context immediately; Citations to them in retained Outputs are
  marked. Disclose backup retention and what deletion cannot recall from external
  providers.
- **Export.** Text Outputs as Word and Markdown, code as `.R`, references as
  BibTeX, and a portable Project export.

## Validation

- **Phase 1.** The pilot medical student writes 20–30 real questions about Papers
  they collected, including questions the Paper Library cannot answer and
  cross-language questions. For each, record the Passages that should be found.
  Measure whether they are retrieved, whether each Citation supports its claim,
  and whether gaps are reported rather than filled. The question set holds private
  research content: keep it outside the repository; tests use synthetic Papers.
- **Phase 2.** With both pilot Researchers, take real Research Questions,
  including one whose feasibility failed in practice, and compare the
  recommendation and Sample Size Calculation with the Researcher's and tutor's
  own judgement and existing tools.
- No fixed deadline, numeric efficiency target, or paid budget has been set.
  Software tests cannot establish real-world usefulness or scientific correctness.

Release blockers in every phase: data loss, cross-Researcher or cross-Project
leakage, patient-data exposure, fabricated Sources, quotes, or results,
unauthorized Decisions, and false completion claims.

## Deferred

Ideas with version history, tutor (supervisor) meeting records, Project stages,
source-linked Project Memory with conflict detection and correction, resumption
summaries, collaboration and roles, tutor accounts, billing, knowledge graphs,
manuscript automation, unattended or scheduled jobs, and standalone dashboards or
weekly reports. Add any of these only through an explicit product decision.

## Document authority

This definition supersedes the 2026-12-05 single-release definition and conflicting
assumptions in [issue #24](https://github.com/NeilYuan0404/knowledge-agent/issues/24),
notably the exclusion of semantic retrieval. [PROJECT_CONTEXT.md](../PROJECT_CONTEXT.md)
is the short orientation; [the development plan](research-os-development-plan.md)
sequences the work. Hosting follows [ADR-0003](adr/0003-hosted-research-workspace.md).
