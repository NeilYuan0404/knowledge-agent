# Answer from collected Papers through retrieval with verified quotes

Status: accepted 2026-12-06. Reverses the exclusion of semantic retrieval in the
2026-12-05 product definition.

Phase 1 answers questions from the Papers a Researcher collected into a Project.
Each Paper's text is extracted once and stored privately for its Project, split into
Passages located by section and page, and indexed with embeddings in PostgreSQL
(pgvector), so no separate search service is needed. Answers cite Passages, and the
server verifies that every quoted span occurs in the Paper's stored text before it
is shown as a Citation. When no Passage supports an answer, the answer reports
**No evidence in the Paper Library**.

## Considered Options

- **No retrieval index; structured Paper summaries plus keyword search** (the
  earlier scope). Rejected: questions over many Papers need retrieval by meaning,
  across Chinese and English, and summaries cannot be quoted verbatim.
- **A dedicated vector database.** Rejected for the pilot: another service to host,
  back up, and isolate, with no benefit at the scale of a few hundred Papers per
  Project.
- **Store only URLs and rebuild from the web** ([ADR-0001](0001-library-stores-urls-and-rebuildable-index.md)).
  Rejected: uploaded PDFs have no public URL, and many Papers are not open access.

## Consequences

- Stored Paper text and files fall under Project isolation, deletion with seven-day
  recovery, and backup. Passages and embeddings are derived and can be rebuilt
  from the stored text, for example when the embedding model changes.
- A Citation carries its own copy of the quote, section, page, and Paper identity,
  so it stays meaningful after re-indexing or deletion of the Paper.
- Computing embeddings through an external API sends Passages to that provider, so
  it requires the Researcher's external AI authorization. The embedding model must
  handle Chinese and English and fit the free-service constraint; it is not yet
  selected.
- PDF extraction fidelity (multi-column layout, tables, figures, references) bounds
  answer quality, so it is verified on the pilot's real PDFs before the index is
  built on it.
- Postgres full-text search handles English but not Chinese out of the box. Whether
  keyword search is combined with vector search is decided by the Phase 1
  evaluation, not up front.
