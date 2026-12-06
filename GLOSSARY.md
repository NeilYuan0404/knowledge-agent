# Research OS

A research copilot where medical researchers collect Papers, get answers cited to
them, and turn a Research Question into a verifiable statistical method.

## Language

### Projects

**Researcher**:
A person conducting medical research who owns one or more **Projects**.
_Avoid_: Owner (as a product persona), sole user

**Project**:
An independent research effort with its own **Paper Library**, **Materials**,
**Conversations**, **Decisions**, **Outputs**, and **Research Log**.
_Avoid_: Study template, chat

**Conversation**:
A sequence of user and assistant messages within one **Project**.
_Avoid_: Project, session

**Research Log**:
The chronological record of a **Project**: Papers added, questions asked,
**Citations** kept, **Decisions**, and notes the **Researcher** writes. It records
events; it does not grade progress or produce reports.
_Avoid_: Weekly report, dashboard, Project Memory

**Material**:
A document, code file, data dictionary, or aggregate result supplied for a
**Project** that is not a **Paper**.
_Avoid_: Patient dataset, memory

### Papers and evidence

**Paper**:
A published research article collected into a **Project**, either uploaded as a file
or added from a literature search. Its text is stored privately for that Project. A
Paper known only by metadata or abstract is labelled as such.
_Avoid_: Article, document, reference

**Paper Library**:
The **Papers** collected in one **Project**.
_Avoid_: Corpus, knowledge base, Library (historical)

**Passage**:
A contiguous excerpt of one **Paper**, located by section and page, used to find and
cite evidence. Passages are derived from the Paper's stored text and can be rebuilt.
_Avoid_: Chunk, snippet

**Source**:
An identifiable origin supporting a claim or **Decision**, such as a **Passage**, a
literature record, a location in a **Material**, or an explicitly recorded
**Researcher** statement.
_Avoid_: Proof, verified truth

**Citation**:
A traceable reference from a claim or **Output** to its supporting **Source**. A
Citation of a **Paper** carries its own copy of the Paper's identity, section, page,
and the quoted text, which the server has verified occurs in the Paper.
_Avoid_: Evidence of scientific validity, footnote

**No evidence in the Paper Library**:
The finding that no **Passage** in the **Project**'s **Paper Library** supports an
answer. It never means the literature has no such evidence.

### Research Question and methods

**Decision**:
A research choice explicitly confirmed by the **Researcher**, with its rationale
and supporting **Sources**, which may later be superseded.
_Avoid_: Suggestion, discussion

**Research Question**:
The specific question a **Project** commits to, confirmed as a **Decision** in
PICO/PECO form together with the design facts that drive method choice: study
design, outcome type, independent or paired groups, repeated measures, covariates.
_Avoid_: Topic, direction, idea

**Method Recommendation**:
Candidate statistical methods for a **Research Question**, with assumptions,
trade-offs, and **Citations** of precedent. A recommendation, not a **Decision**.
_Avoid_: Chosen method, answer

**Sample Size Calculation**:
A sample size or power result computed by code from recorded inputs and method,
with R code that reproduces it. Never a model estimate.
_Avoid_: Estimate, guess

**Resource Profile**:
What the **Researcher**'s institution can provide, in aggregate only: patients per
condition and period, existing cohorts or databases, follow-up time, equipment,
and approval lead time.
_Avoid_: Patient list, dataset

**Feasibility Assessment**:
A comparison of a **Sample Size Calculation** with the **Resource Profile** that
names blockers. It informs the Researcher and tutor; it does not approve a study.
_Avoid_: Approval, verdict

### Outputs

**Output**:
An identifiable product of research work, such as a Statistical Analysis Plan,
protocol draft, R script, or aggregate result, with its revisions and review status.
_Avoid_: Message, completed task

**Accepted Output**:
A specific revision of an **Output** explicitly reviewed and accepted by the
**Researcher**; acceptance does not establish scientific truth.
_Avoid_: Generated output, verified finding

**Project Memory** (deferred):
The retained understanding of a **Project**, distinguishing confirmed information,
suggestions, open questions, and superseded **Decisions**, with their origins.
_Avoid_: Chat summary, knowledge base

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
