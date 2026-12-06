"""Server-defined workflow registry."""

from app.research.literature import LITERATURE_SEARCH
from app.research.objective_steps import DISCUSSION
from app.research.output_drafting import DRAFT_OUTPUT

OBJECTIVES = {
    "discussion": DISCUSSION,
    "literature_search": LITERATURE_SEARCH,
    "draft_output": DRAFT_OUTPUT,
}
