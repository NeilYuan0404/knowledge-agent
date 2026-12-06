"""Project-scoped literature receipts and resolvable Source snapshots."""

from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException
from pydantic import StringConstraints, field_validator
from sqlmodel import Session, col, select

from app.api.deps import SessionDep
from app.research import europe_pmc
from app.research.auth import ResearcherId
from app.research.europe_pmc import LiteratureSourceView, SearchReceipt, SearchResult
from app.research.models import (
    ResearchLiteratureSearch,
    ResearchLiteratureSource,
    ResearchMessage,
    ResearchObjective,
)
from app.research.objective_steps import (
    ObjectiveContext,
    ObjectiveOptions,
    ObjectivePlan,
    ObjectiveStep,
    ReadOnlyError,
    ReadOnlyInput,
    StepResult,
)
from app.research.projects import read_project

router = APIRouter(
    tags=["research-literature"], prefix="/projects/{project_id}/literature"
)


class LiteratureSearchOptions(ObjectiveOptions):
    public_query: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=512)
    ]
    approved_public_query: Literal[True]

    @field_validator("approved_public_query", mode="before")
    @classmethod
    def require_approval(cls, value: object) -> bool:
        if value is not True:
            raise ValueError("Explicit approval of the public query is required.")
        return True

    @field_validator("public_query")
    @classmethod
    def validate_public_query(cls, value: str) -> str:
        if not value.isprintable():
            raise ValueError("The public search expression must be a single line.")
        return value


class LiteratureSearchView(SearchReceipt):
    id: UUID
    objective_id: UUID
    message_id: int
    question: str
    sources: list[LiteratureSourceView]


class LiteratureReadError(ReadOnlyError):
    def __init__(self, error: europe_pmc.SearchError) -> None:
        super().__init__(retryable=error.retryable, retry_after=error.retry_after)
        self.result = error.result


def prepare_search(_session: Session, context: ObjectiveContext) -> ReadOnlyInput:
    assert isinstance(context.options, LiteratureSearchOptions)
    public_query = context.options.public_query

    async def fetch() -> StepResult:
        try:
            result = await europe_pmc.search(public_query)
        except europe_pmc.SearchError as error:
            raise LiteratureReadError(error) from error
        return StepResult(result.model_dump(mode="json"), "已保存 Europe PMC 检索记录")

    return ReadOnlyInput(fetch)


def save_search(
    session: Session, context: ObjectiveContext, result: SearchResult
) -> None:
    summaries = {
        "completed": "已保存 Europe PMC 检索结果。",
        "empty": "Europe PMC 未返回匹配记录。",
        "partial": "Europe PMC 返回了部分可识别的记录。",
        "unavailable": "Europe PMC 暂时无法完成检索。",
        "rate_limited": "Europe PMC 已限制请求频率。",
        "malformed": "无法读取 Europe PMC 返回的检索结果。",
    }
    message = ResearchMessage(
        project_id=context.project_id,
        conversation_id=context.conversation_id,
        request_id=uuid4(),
        author="assistant",
        content=summaries[result.status],
    )
    session.add(message)
    session.flush()
    assert message.id is not None
    search = ResearchLiteratureSearch(
        project_id=context.project_id,
        objective_id=context.objective_id,
        message_id=message.id,
        searched_at=result.searched_at,
        receipt=result.model_dump(mode="json", exclude={"sources"}),
    )
    session.add(search)
    session.flush()
    for position, source in enumerate(result.sources):
        session.add(
            ResearchLiteratureSource(
                project_id=context.project_id,
                search_id=search.id,
                position=position,
                record=source.model_dump(mode="json"),
            )
        )


def commit_search(
    session: Session, context: ObjectiveContext, result: StepResult
) -> None:
    save_search(session, context, SearchResult.model_validate(result.value))


def commit_failed_search(
    session: Session, context: ObjectiveContext, error: ReadOnlyError
) -> None:
    assert isinstance(error, LiteratureReadError)
    save_search(session, context, error.result)


LITERATURE_SEARCH = ObjectivePlan(
    steps=(
        ObjectiveStep(
            "literature_search",
            prepare_search,
            commit=commit_search,
            commit_read_failure=commit_failed_search,
        ),
    ),
    options=LiteratureSearchOptions,
)


def source_view(source: ResearchLiteratureSource) -> LiteratureSourceView:
    return LiteratureSourceView.model_validate({"id": source.id, **source.record})


def require_literature_source(
    session: Session, project_id: UUID, source_id: UUID
) -> LiteratureSourceView:
    source = session.exec(
        select(ResearchLiteratureSource).where(
            ResearchLiteratureSource.project_id == project_id,
            ResearchLiteratureSource.id == source_id,
        )
    ).first()
    if source is None:
        raise HTTPException(404, "Literature Source not found")
    return source_view(source)


@router.get("/searches")
def list_literature_searches(
    project_id: UUID, session: SessionDep, researcher: ResearcherId
) -> list[LiteratureSearchView]:
    read_project(project_id, session, researcher)
    searches = session.exec(
        select(ResearchLiteratureSearch, ResearchObjective.content)
        .join(
            ResearchObjective,
            (col(ResearchObjective.project_id) == ResearchLiteratureSearch.project_id)
            & (col(ResearchObjective.id) == ResearchLiteratureSearch.objective_id),
        )
        .where(ResearchLiteratureSearch.project_id == project_id)
        .order_by(
            col(ResearchLiteratureSearch.searched_at), col(ResearchLiteratureSearch.id)
        )
    ).all()
    sources_by_search: dict[UUID, list[LiteratureSourceView]] = {}
    sources = session.exec(
        select(ResearchLiteratureSource)
        .where(ResearchLiteratureSource.project_id == project_id)
        .order_by(col(ResearchLiteratureSource.position))
    )
    for source in sources:
        sources_by_search.setdefault(source.search_id, []).append(source_view(source))
    return [
        LiteratureSearchView.model_validate(
            {
                **search.receipt,
                "id": search.id,
                "objective_id": search.objective_id,
                "message_id": search.message_id,
                "question": question,
                "sources": sources_by_search.get(search.id, []),
            }
        )
        for search, question in searches
    ]


@router.get("/sources/{source_id}")
def read_literature_source(
    project_id: UUID, source_id: UUID, session: SessionDep, researcher: ResearcherId
) -> LiteratureSourceView:
    read_project(project_id, session, researcher)
    return require_literature_source(session, project_id, source_id)
