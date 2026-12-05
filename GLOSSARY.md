# Research OS

A research workspace where medical researchers use evidence, decisions, and saved
outputs to continue work across conversations and advance their projects.

## Language

**Researcher**:
A person conducting medical research who owns one or more **Projects**.
_Avoid_: Owner (as a product persona), sole user

**Project**:
An independent research effort with its own objectives, materials, **Conversations**,
**Decisions**, open questions, and **Outputs**.
_Avoid_: Study template, chat

**Conversation**:
A sequence of user and assistant messages within one **Project**.
_Avoid_: Project, session

**Material**:
A document, code file, data dictionary, or aggregate result supplied for a **Project**.
_Avoid_: Patient dataset, memory

**Source**:
An identifiable origin supporting a claim or **Decision**, such as a passage in a
**Material**, a literature record, or an explicitly recorded researcher statement.
_Avoid_: Proof, verified truth

**Citation**:
A traceable reference from a claim or **Output** to its supporting **Source**.
_Avoid_: Evidence of scientific validity

**Project Memory**:
The retained understanding of a **Project**, distinguishing confirmed information,
suggestions, open questions, and superseded **Decisions**, with their origins.
_Avoid_: Chat summary, knowledge base

**Decision**:
A research choice explicitly confirmed by the **Researcher**, with its rationale
and supporting **Sources**, which may later be superseded.
_Avoid_: Suggestion, discussion

**Output**:
An identifiable product of research work, such as a protocol draft, analysis plan,
R script, or aggregate result, with its revisions and review status.
_Avoid_: Message, completed task

**Accepted Output**:
A specific revision of an **Output** explicitly reviewed and accepted by the
**Researcher**; acceptance does not establish scientific truth.
_Avoid_: Generated output, verified finding

## Historical article-retrieval vocabulary

The terms below describe the preceding article-retrieval product only. They do not
add Research OS requirements. Where names overlap, the definitions above govern
Research OS; historical definitions retain their original context.

### Articles

**Article**:
A piece of technical writing published on the web, known to the system by its URL. The system refers to Articles; it does not own copies of them.
_Avoid_: Post, blog, document, bookmark, clip, saved page

**Origin**:
Whether an **Article** is **Authored** or **Collected**. Every Article has exactly one.

**Authored Article**:
An **Article** written by the owner. Only Authored Articles can serve as evidence of the owner's own experience.
_Avoid_: My post, own article

**Collected Article**:
An **Article** written by someone else that the owner added to the **Library**. It can explain or give context to a topic, but never counts as evidence of the owner's experience.
_Avoid_: Bookmark, reference, external article

**Library**:
The set of all **Articles**, of both **Origins**, that the owner has added.
_Avoid_: Corpus, collection, knowledge base

**Author Identity**:
A place where the owner publishes, such as a CSDN profile or a blog domain. An **Article** found under an Author Identity is **Authored** by default, and the owner can override that.
_Avoid_: Account, profile, platform

**Passage**:
A contiguous excerpt of one **Article**, located under that Article's headings, used to find and cite evidence. Passages are derived: they can be discarded and rebuilt from the Article's URL at any time, and they are never an archive of the Article.
_Avoid_: Chunk, snippet, segment

### Conversations

**Conversation**:
One thread of **Messages** between the owner and the assistant.
_Avoid_: Session, thread

**Message**:
One turn in a **Conversation**, written by either the owner or the assistant. An assistant Message that draws on the **Library** carries **Citations**.
_Avoid_: Answer, response

**Citation**:
A reference from an assistant **Message** to the evidence behind it, carrying its own copy of what it cites: the **Article**'s URL and **Origin**, the heading trail, and the quoted text of the **Passage**. It stays meaningful after Passages are rebuilt or the Article disappears.
_Avoid_: Source, reference, footnote

### Evidence findings

**No documented use**:
The finding that no **Authored Article** documents the owner's experience with the subject asked about. It never means "the owner has never done this".

**No evidence in the library**:
The finding that no **Article** of either **Origin** covers the subject asked about.
