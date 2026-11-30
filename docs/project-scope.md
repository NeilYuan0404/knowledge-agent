# Knowledge Agent

A personal knowledge platform built with FastAPI, PostgreSQL, and React.
Its first goal is to retrieve technical details buried in approximately 40 Chinese
project articles, preserving the evidence and context behind each result.

## Current state

This initial commit establishes the existing Full Stack FastAPI Template as the
application baseline. Article ingestion, passage search, and cited answers are
planned, not implemented. This scaffold is not yet a production release.

## First delivery

1. Import article bodies with titles, source URLs, publication dates, code, and image references.
2. Store canonical articles independently of derived search passages.
3. Provide authenticated personal search with passages and source context.
4. Add answers and cross-article comparisons with citations to retrieved evidence.
5. Evaluate against roughly 20 real questions, including missing-evidence cases.

Initial acceptance examples:

- 我在哪用过 RDMA？
- 我使用过的高性能网络技术汇总与对比？
- 线程池有什么用，我怎么用的？

Missing evidence means “no documented use found,” not “you have never used it.”
Answers must not invent experience or supplement article evidence silently.

## Scope and delivery criteria

The first release is private and used by the author. Later milestones add public
blog pages, authoring, and eventually visitor search. Public registration and
visitor AI access are outside the first release. Original articles remain the
source of truth; search data can be rebuilt.

Production acceptance requires repeatable deployment, authentication, persistent
storage, automated checks, useful logs, tested backup recovery, and demonstrated
retrieval quality. The initial operating budget ceiling is CNY 100–200/month;
actual costs remain to be measured. External model APIs may process public articles.

CSDN profile discovery works, but complete article extraction remains unverified.
Validate original Markdown/export availability or extraction fidelity before
building around automated CSDN imports.

## Development

See [development.md](../development.md) and [backend/README.md](../backend/README.md)
for the inherited template setup. Keep local secrets in `.env`; never commit it.
