# The Library stores URLs and a rebuildable index, not copies of Articles

Status: historical article-retrieval product only. Research OS follows
[ADR-0003](0003-hosted-research-workspace.md); this record does not constrain its design.

Articles stay on the platforms where they were published, including the owner's own CSDN articles. The Library records each Article's URL and Origin, and keeps only a derived Passage index (Passages and embeddings) built by fetching the Article once. The index can be thrown away and rebuilt from the URLs, so it is never treated as an archive. When an Article's link dies, its Passages disappear on the next rebuild, and Citations already in Conversations keep their own quoted text.

## Considered Options

- **Import and store Article bodies as the source of truth** (the original plan). Rejected: the owner does not want the repository or server to hold copies of Articles, their own or anyone else's.
- **URLs only, fetching pages live for every question.** Rejected: too slow, a model call per page per question, and fragile against page changes and scraping defences.
- **An index of summaries or extracted facts instead of verbatim Passages.** Rejected: Citations could no longer quote the original wording.

## Consequences

Retrieval depends on fetching pages reliably, which makes CSDN extraction fidelity the first thing to verify in phase 2. Rebuilding the index can lose evidence that was available before.
