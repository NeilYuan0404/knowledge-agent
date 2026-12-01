# Knowledge Agent

A private agent that answers questions from technical articles on the web, citing them, and keeping the author's own experience distinct from what others have written.

## Language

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
_Avoid_: Chat, session, thread

**Message**:
One turn in a **Conversation**, written by either the owner or the assistant. An assistant Message that draws on the **Library** carries **Citations**.
_Avoid_: Answer, reply, response

**Citation**:
A reference from an assistant **Message** to the evidence behind it, carrying its own copy of what it cites: the **Article**'s URL and **Origin**, the heading trail, and the quoted text of the **Passage**. It stays meaningful after Passages are rebuilt or the Article disappears.
_Avoid_: Source, reference, footnote

### Evidence findings

**No documented use**:
The finding that no **Authored Article** documents the owner's experience with the subject asked about. It never means "the owner has never done this".

**No evidence in the library**:
The finding that no **Article** of either **Origin** covers the subject asked about.
