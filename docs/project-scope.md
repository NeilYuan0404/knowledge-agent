# Knowledge Agent

A private LLM assistant built with FastAPI, PostgreSQL, and React. It answers
questions from technical **Articles** on the web, cites its evidence, and keeps the
owner's own experience (**Authored Articles**) distinct from what others have
written (**Collected Articles**). See [GLOSSARY.md](../GLOSSARY.md) for the
project's terms.

## Current state

The Full Stack FastAPI Template is the application baseline: password login,
PostgreSQL, migrations, and deployment configuration. Chat, the **Library**, and
cited answers are planned, not implemented. This scaffold is not yet a
production release.

## What the system stores

- **Articles are not copied.** The **Library** holds each Article's URL, its
  **Origin**, and the owner's **Author Identities**. Articles stay on the
  platforms where they were published. See
  [ADR 0001](adr/0001-library-stores-urls-and-rebuildable-index.md).
- **Passages are a derived index.** When an Article is added, the server fetches
  it once and keeps **Passages** and their embeddings for search. The index can
  be discarded and rebuilt from the URLs; when a link dies, its Passages go on
  the next rebuild.
- **Conversations stay in the browser.** The server relays **Messages** to the
  model and keeps nothing afterwards. Logs record metadata only, never Message
  content. Conversations can be exported and imported as files for backup. See
  [ADR 0002](adr/0002-conversations-live-in-the-browser.md).

## Roadmap

### Phase 1: LLM chat

1. Chat in **Conversations** behind the existing login.
2. One OpenAI-compatible endpoint, with base URL, key, and model names set in
   configuration.
3. Conversations stored in the browser, with file export and import.
4. Server-enforced limits on token usage.
5. The assistant answers general questions normally, but makes no claims about
   the owner's experience: there is no Library yet.

### Phase 2: RAG over the Library

1. **Spike first:** verify that CSDN pages, including code blocks, can be
   fetched and extracted faithfully from a handful of the owner's ~40 existing
   articles. There is no Markdown export to fall back on.
2. Add Articles by pasting a URL. **Origin** is Authored when the URL falls
   under an **Author Identity** (the CSDN profile first; others added as the
   owner publishes elsewhere), otherwise Collected; the owner can override it.
3. Build the Passage index, with code kept intact and images as references
   only.
4. Answer and summarise with **Citations**. Each Citation carries the Article's
   URL and Origin, its heading trail, and the quoted text, so it remains
   meaningful after the index is rebuilt.
5. Questions about the owner's experience ("我在哪用过…", "Did I…") draw
   evidence only from Authored Articles. Collected Articles explain and give
   context, labelled as such.
6. Report gaps strictly: **No documented use** (no Authored Article covers it)
   and **No evidence in the library** (no Article covers it). Never fill a gap
   from model knowledge without saying so.
7. Questions and Passages may be in Chinese or English; answers use the
   question's language and quote evidence verbatim.
8. A cross-posted piece is two Articles; near-identical Passages are
   deduplicated at answer time.
9. Evaluate against roughly 20 real questions, including missing-evidence and
   cross-language cases, and check embedding quality as part of it.

Acceptance examples:

- 我在哪用过 RDMA？
- 我使用过的高性能网络技术汇总与对比？
- 线程池有什么用，我怎么用的？

### Phase 3: Agents

Multi-step work over the Library, such as breaking a comparison into
sub-questions and searching repeatedly. To be defined. One rule is settled: only
the owner adds Articles to the Library, never an Agent.

### Later

A browser extension for adding Articles, public blog pages, and visitor search.
Visitors would see Citations of both Origins, labelled and linked to the
original page. How visitor Conversations are handled is decided at that
milestone.

## Delivery criteria

Production acceptance requires repeatable deployment, authentication,
persistent storage, automated checks, useful logs, tested backup recovery, and
demonstrated retrieval quality. Deployment is abroad, likely on AWS. External
model APIs may process the Articles, since they are public.

## Open questions

- **Budget and usage limits.** The monthly operating budget and the exact token
  limits are not decided. The limits themselves are required from phase 1.
- **Agents.** What phase 3 delivers beyond the rule above.
- **Conversation storage technique.** IndexedDB is the likely choice, since
  Conversations will outgrow localStorage; decided at implementation.

## Development

See [development.md](../development.md) and [backend/README.md](../backend/README.md)
for the inherited template setup. Keep local secrets in `.env`; never commit it.
