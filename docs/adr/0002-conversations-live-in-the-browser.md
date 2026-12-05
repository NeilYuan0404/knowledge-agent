# Conversations live only in the browser

Status: historical article-retrieval product only. Research OS follows
[ADR-0003](0003-hosted-research-workspace.md); this record does not constrain its design.

Conversations are stored in the owner's browser, never in the server's database. The server only relays Messages to the model, because the API key cannot be exposed to the browser. It keeps nothing after the reply and logs metadata only (timing, token counts, errors), never Message content. File export and import is the way to back up Conversations or move them between devices.

## Consequences

- Clearing site data, using a private window, or switching devices loses Conversations that were not exported.
- Because a Conversation can outlive the server's Passage index, a Citation must carry its own evidence (URL, Origin, heading trail, quoted text) rather than reference a Passage by ID.
- The server cannot search past Conversations or use them as evaluation data. Evaluation questions have to be kept separately.
