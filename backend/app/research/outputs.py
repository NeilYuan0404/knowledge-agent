"""Researcher edits, proposal review and revision history."""

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, field_validator
from sqlmodel import Session, col, select

from app.api.deps import SessionDep
from app.models import get_datetime_utc
from app.research.auth import ResearcherId, SameOrigin
from app.research.memory_sources import SourceOrigin, SourceView, source_view
from app.research.models import (
    OutputKind,
    OutputRevisionKind,
    ResearchOutput,
    ResearchOutputRevision,
)
from app.research.objective_runner import locked_project
from app.research.output_records import (
    CITATION_MARKER,
    DEFAULT_TITLE,
    OutputContent,
    OutputLanguage,
    OutputTitle,
    create_output,
    current_revision,
    require_output,
    revisions,
)
from app.research.projects import read_project

router = APIRouter(tags=["research-outputs"], prefix="/projects/{project_id}/outputs")


class OutputInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    kind: OutputKind
    language: OutputLanguage = "中文"
    title: OutputTitle | None = None


class RevisionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    expected_revision: UUID


class EditInput(RevisionInput):
    content: OutputContent


class UseRevisionInput(RevisionInput):
    revision_id: UUID


class ReviewInput(UseRevisionInput):
    reviewed: Literal[True]

    @field_validator("reviewed", mode="before")
    @classmethod
    def explicit_review(cls, value: object) -> bool:
        if value is not True:
            raise ValueError("Explicit Researcher review is required")
        return True


class OutputSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    kind: OutputKind
    title: str
    language: str
    created_at: datetime


class CitationView(SourceView):
    origin_project_id: UUID
    label: str


class RevisionView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    number: int
    kind: OutputRevisionKind
    base_id: UUID | None
    source_revision_id: UUID | None
    content: str
    created_at: datetime
    reviewed_by: UUID | None
    reviewed_at: datetime | None
    citations: list[CitationView]
    unresolved_citations: list[str]


class OutputView(OutputSummary):
    current: RevisionView
    accepted_revision_id: UUID | None
    revisions: list[RevisionView]


def revision_view(
    session: Session, researcher: UUID, revision: ResearchOutputRevision
) -> RevisionView:
    citations = []
    for reference in revision.citations:
        origin_project_id = UUID(str(reference["origin_project_id"]))
        source = source_view(
            session,
            researcher,
            origin_project_id,
            SourceOrigin.model_validate(
                {key: reference[key] for key in ("kind", "source_id", "locator")}
            ),
        )
        citations.append(
            CitationView(
                **source.model_dump(),
                origin_project_id=origin_project_id,
                label=str(reference["label"]),
            )
        )
    return RevisionView.model_validate(
        {
            **revision.model_dump(),
            "citations": citations,
            "unresolved_citations": sorted(
                set(CITATION_MARKER.findall(revision.content))
                - {citation.label for citation in citations if citation.available}
            ),
            "created_at": revision.created_at.astimezone(UTC),
            "reviewed_at": revision.reviewed_at.astimezone(UTC)
            if revision.reviewed_at
            else None,
        }
    )


def output_view(
    session: Session, researcher: UUID, output: ResearchOutput
) -> OutputView:
    history = [
        revision_view(session, researcher, item)
        for item in revisions(session, output.id)
    ]
    current = next(item for item in history if item.kind != "proposal")
    reviewed = [item for item in history if item.reviewed_at is not None]
    accepted = max(
        reviewed, key=lambda item: item.reviewed_at or item.created_at, default=None
    )
    return OutputView(
        **OutputSummary.model_validate(output).model_dump(),
        current=current,
        accepted_revision_id=accepted.id if accepted else None,
        revisions=history,
    )


def lock_owned_project(session: Session, researcher: UUID, project_id: UUID) -> None:
    project = locked_project(session, project_id)
    if project is None or project.owner_id != researcher:
        raise HTTPException(404, "Project not found")


@router.get("")
def list_outputs(
    project_id: UUID, session: SessionDep, researcher: ResearcherId
) -> list[OutputSummary]:
    read_project(project_id, session, researcher)
    return [
        OutputSummary.model_validate(output)
        for output in session.exec(
            select(ResearchOutput)
            .where(ResearchOutput.project_id == project_id)
            .order_by(col(ResearchOutput.created_at).desc(), col(ResearchOutput.id))
        )
    ]


@router.post("", status_code=201, dependencies=[SameOrigin])
def start_output(
    project_id: UUID, body: OutputInput, session: SessionDep, researcher: ResearcherId
) -> OutputView:
    lock_owned_project(session, researcher, project_id)
    output = create_output(
        session,
        project_id,
        body.request_id,
        body.kind,
        body.language,
        body.title or DEFAULT_TITLE[body.kind],
    )
    view = output_view(session, researcher, output)
    session.commit()
    return view


@router.get("/{output_id}")
def read_output(
    project_id: UUID, output_id: UUID, session: SessionDep, researcher: ResearcherId
) -> OutputView:
    read_project(project_id, session, researcher)
    return output_view(
        session, researcher, require_output(session, project_id, output_id)
    )


def require_current(
    session: Session, researcher: UUID, current: ResearchOutputRevision, expected: UUID
) -> None:
    if current.id != expected:
        raise HTTPException(
            409,
            {
                "message": "Output revision changed",
                "current": revision_view(session, researcher, current).model_dump(
                    mode="json"
                ),
            },
        )


def append_revision(
    session: Session,
    researcher: UUID,
    project_id: UUID,
    output_id: UUID,
    body: EditInput | UseRevisionInput,
    kind: OutputRevisionKind,
) -> RevisionView:
    lock_owned_project(session, researcher, project_id)
    require_output(session, project_id, output_id)
    history = revisions(session, output_id)
    current = current_revision(history)
    source_id = body.revision_id if isinstance(body, UseRevisionInput) else None
    replay = next(
        (item for item in history if item.request_id == body.request_id), None
    )
    if replay is not None:
        if (
            replay.kind != kind
            or replay.base_id != body.expected_revision
            or replay.source_revision_id != source_id
            or (isinstance(body, EditInput) and replay.content != body.content)
        ):
            raise HTTPException(409, "Request already used with different content")
        return revision_view(session, researcher, replay)
    require_current(session, researcher, current, body.expected_revision)
    source = next((item for item in history if item.id == source_id), None)
    if isinstance(body, EditInput):
        content = body.content
        citations = [
            citation
            for citation in current.citations
            if f"[{citation['label']}]" in content
        ]
    else:
        if source is None:
            raise HTTPException(404, "Revision not found")
        if kind == "applied":
            if source.kind != "proposal":
                raise HTTPException(422, "Select an AI proposal")
            if source.base_id != current.id:
                raise HTTPException(409, "Proposal is based on an earlier revision")
        if kind == "restored" and source.kind == "proposal":
            raise HTTPException(422, "Apply an AI proposal explicitly")
        content, citations = source.content, source.citations
    revision = ResearchOutputRevision(
        output_id=output_id,
        request_id=body.request_id,
        number=history[0].number + 1,
        kind=kind,
        base_id=current.id,
        source_revision_id=source_id,
        content=content,
        citations=citations,
    )
    session.add(revision)
    view = revision_view(session, researcher, revision)
    session.commit()
    return view


@router.post("/{output_id}/edits", status_code=201, dependencies=[SameOrigin])
def save_edit(
    project_id: UUID,
    output_id: UUID,
    body: EditInput,
    session: SessionDep,
    researcher: ResearcherId,
) -> RevisionView:
    return append_revision(
        session, researcher, project_id, output_id, body, "researcher"
    )


@router.post("/{output_id}/applications", status_code=201, dependencies=[SameOrigin])
def apply_proposal(
    project_id: UUID,
    output_id: UUID,
    body: UseRevisionInput,
    session: SessionDep,
    researcher: ResearcherId,
) -> RevisionView:
    return append_revision(session, researcher, project_id, output_id, body, "applied")


@router.post("/{output_id}/restorations", status_code=201, dependencies=[SameOrigin])
def restore_revision(
    project_id: UUID,
    output_id: UUID,
    body: UseRevisionInput,
    session: SessionDep,
    researcher: ResearcherId,
) -> RevisionView:
    return append_revision(session, researcher, project_id, output_id, body, "restored")


@router.post("/{output_id}/reviews", dependencies=[SameOrigin])
def review_revision(
    project_id: UUID,
    output_id: UUID,
    body: ReviewInput,
    session: SessionDep,
    researcher: ResearcherId,
) -> RevisionView:
    lock_owned_project(session, researcher, project_id)
    require_output(session, project_id, output_id)
    history = revisions(session, output_id)
    current = current_revision(history)
    if body.revision_id != body.expected_revision:
        raise HTTPException(422, "Review must identify the exact draft revision")
    replay = next(
        (item for item in history if item.review_request_id == body.request_id), None
    )
    if replay is not None:
        if replay.id != body.revision_id:
            raise HTTPException(409, "Request already used with different content")
        return revision_view(session, researcher, replay)
    require_current(session, researcher, current, body.expected_revision)
    if not current.content.strip():
        raise HTTPException(422, "Review requires a nonempty draft")
    if current.reviewed_at is None:
        current.review_request_id = body.request_id
        current.reviewed_by = researcher
        current.reviewed_at = get_datetime_utc()
    view = revision_view(session, researcher, current)
    session.commit()
    return view
