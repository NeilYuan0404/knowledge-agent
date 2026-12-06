"""Server-defined workflow registry."""

from app.research.literature import LITERATURE_SEARCH
from app.research.objective_steps import DISCUSSION

OBJECTIVES = {"discussion": DISCUSSION, "literature_search": LITERATURE_SEARCH}
