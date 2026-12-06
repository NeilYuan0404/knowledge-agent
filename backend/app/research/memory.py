from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlmodel import col, select

from app.api.deps import SessionDep
from app.research.auth import ResearcherId, SameOrigin
from app.research.memory_sources import (
    SourceOption,
    SourceOrigin,
    SourceView,
    available_sources,
    resolve_source,
    source_view,
)
from app.research.models import (
    MemoryKind,
    ResearchMemoryConfirmation,
    ResearchMemoryProposal,
    ResearchMessage,
    ResearchProject,
)

router = APIRouter(tags=["research-memory"], prefix="/projects/{project_id}/memory")

MemoryText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)
]


class MessageOrigin(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversation_id: UUID
    message_id: int = Field(ge=1, le=2**63 - 1)


class MessageOriginView(MessageOrigin):
    author: str
    content: str


class ProposalInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    kind: MemoryKind
    statement: MemoryText
    rationale: MemoryText | None = None
    message: MessageOrigin
    sources: list[SourceOrigin] = Field(default_factory=list, max_length=20)

    @field_validator("sources")
    @classmethod
    def distinct_sources(cls, sources: list[SourceOrigin]) -> list[SourceOrigin]:
        if len(
            {(source.kind, source.source_id, source.locator) for source in sources}
        ) != len(sources):
            raise ValueError("Each Source location may be selected only once")
        return sources


class ConfirmationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    expected_version: int = Field(ge=0)
    proposal_ids: list[UUID] = Field(min_length=1, max_length=30)

    @field_validator("proposal_ids")
    @classmethod
    def distinct_proposals(cls, ids: list[UUID]) -> list[UUID]:
        if len(set(ids)) != len(ids):
            raise ValueError("Each proposal may be selected only once")
        return sorted(ids)


class ConfirmationView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    researcher_id: UUID
    version: int
    confirmed_at: datetime


class ConfirmationReceipt(ConfirmationView):
    proposal_ids: list[UUID]


class ProposalView(BaseModel):
    id: UUID
    kind: MemoryKind
    statement: str
    rationale: str | None
    message: MessageOriginView
    sources: list[SourceView]
    confirmation: ConfirmationView | None = None


class ProjectMemoryView(BaseModel):
    version: int
    proposed: list[ProposalView] = Field(default_factory=list)
    confirmed: list[ProposalView] = Field(default_factory=list)
    open_questions: list[ProposalView] = Field(default_factory=list)
    available_sources: list[SourceOption] = Field(default_factory=list)


def require_memory_project(
    session: SessionDep, researcher: UUID, project_id: UUID, *, read: bool = False
) -> ResearchProject:
    project = session.exec(
        select(ResearchProject)
        .where(ResearchProject.id == project_id, ResearchProject.owner_id == researcher)
        .with_for_update(read=read)
    ).first()
    if project is None:
        raise HTTPException(404, "Project not found")
    return project


def proposal_view(
    session: SessionDep,
    researcher: UUID,
    proposal: ResearchMemoryProposal,
    message: ResearchMessage,
    confirmation: ResearchMemoryConfirmation | None = None,
) -> ProposalView:
    return ProposalView(
        id=proposal.id,
        kind=proposal.kind,
        statement=proposal.statement,
        rationale=proposal.rationale,
        sources=[
            source_view(
                session,
                researcher,
                proposal.project_id,
                SourceOrigin.model_validate(source),
            )
            for source in proposal.sources
        ],
        message=MessageOriginView(
            conversation_id=message.conversation_id,
            message_id=proposal.message_id,
            author=message.author,
            content=message.content,
        ),
        confirmation=ConfirmationView.model_validate(confirmation)
        if confirmation
        else None,
    )


@router.get("")
def read_project_memory(
    project_id: UUID, session: SessionDep, researcher: ResearcherId
) -> ProjectMemoryView:
    project = require_memory_project(session, researcher, project_id, read=True)
    memory = ProjectMemoryView(
        version=project.memory_version,
        available_sources=available_sources(session, researcher, project_id),
    )
    rows = session.exec(
        select(ResearchMemoryProposal, ResearchMessage, ResearchMemoryConfirmation)
        .join(ResearchMessage)
        .outerjoin(ResearchMemoryConfirmation)
        .where(ResearchMemoryProposal.project_id == project_id)
        .order_by(
            col(ResearchMemoryProposal.created_at), col(ResearchMemoryProposal.id)
        )
    )
    for proposal, message, confirmation in rows:
        view = proposal_view(session, researcher, proposal, message, confirmation)
        if view.confirmation:
            memory.confirmed.append(view)
        elif view.kind == "open_question":
            memory.open_questions.append(view)
        else:
            memory.proposed.append(view)
    return memory


@router.post("/proposals", status_code=201, dependencies=[SameOrigin])
def record_proposal(
    project_id: UUID, body: ProposalInput, session: SessionDep, researcher: ResearcherId
) -> ProposalView:
    project = require_memory_project(session, researcher, project_id)
    message = session.exec(
        select(ResearchMessage).where(
            ResearchMessage.project_id == project_id,
            ResearchMessage.conversation_id == body.message.conversation_id,
            ResearchMessage.id == body.message.message_id,
        )
    ).first()
    if message is None:
        raise HTTPException(404, "Original Message not found")

    origin_data = [source.model_dump(mode="json") for source in body.sources]
    proposal = ResearchMemoryProposal(
        project_id=project_id,
        request_id=body.request_id,
        kind=body.kind,
        statement=body.statement,
        rationale=body.rationale,
        conversation_id=body.message.conversation_id,
        message_id=body.message.message_id,
        sources=origin_data,
    )
    existing = session.exec(
        select(ResearchMemoryProposal).where(
            ResearchMemoryProposal.project_id == project_id,
            ResearchMemoryProposal.request_id == body.request_id,
        )
    ).first()
    if existing:
        if (
            existing.kind != proposal.kind
            or existing.statement != proposal.statement
            or existing.rationale != proposal.rationale
            or existing.conversation_id != proposal.conversation_id
            or existing.message_id != proposal.message_id
            or existing.sources != proposal.sources
        ):
            raise HTTPException(409, "Request already used with different content")
        confirmation = (
            session.get(ResearchMemoryConfirmation, existing.confirmation_id)
            if existing.confirmation_id
            else None
        )
        return proposal_view(session, researcher, existing, message, confirmation)

    for origin in body.sources:
        resolve_source(session, researcher, project_id, origin)
    project.memory_version += 1
    session.add(proposal)
    result = proposal_view(session, researcher, proposal, message)
    session.commit()
    return result


@router.post("/confirmations", status_code=201, dependencies=[SameOrigin])
def confirm_proposals(
    project_id: UUID,
    body: ConfirmationInput,
    session: SessionDep,
    researcher: ResearcherId,
) -> ConfirmationReceipt:
    project = require_memory_project(session, researcher, project_id)
    selected = session.exec(
        select(ResearchMemoryProposal)
        .where(
            ResearchMemoryProposal.project_id == project_id,
            col(ResearchMemoryProposal.id).in_(body.proposal_ids),
        )
        .order_by(col(ResearchMemoryProposal.id))
    ).all()
    existing = session.exec(
        select(ResearchMemoryConfirmation).where(
            ResearchMemoryConfirmation.project_id == project_id,
            ResearchMemoryConfirmation.request_id == body.request_id,
        )
    ).first()
    if existing:
        recorded_ids = session.exec(
            select(ResearchMemoryProposal.id)
            .where(
                ResearchMemoryProposal.project_id == project_id,
                ResearchMemoryProposal.confirmation_id == existing.id,
            )
            .order_by(col(ResearchMemoryProposal.id))
        ).all()
        if (
            existing.researcher_id != researcher
            or existing.version != body.expected_version + 1
            or list(recorded_ids) != body.proposal_ids
        ):
            raise HTTPException(409, "Request already used with different content")
        return ConfirmationReceipt.model_validate(
            existing.model_dump() | {"proposal_ids": recorded_ids}
        )

    if project.memory_version != body.expected_version:
        raise HTTPException(
            409, "Project Memory changed. Review the current proposals."
        )
    if len(selected) != len(body.proposal_ids):
        raise HTTPException(404, "Proposal not found")
    if any(
        proposal.confirmation_id or proposal.kind == "open_question"
        for proposal in selected
    ):
        raise HTTPException(
            409, "Each selected proposal must still be awaiting confirmation"
        )

    project.memory_version += 1
    for proposal in selected:
        for source in proposal.sources:
            origin = SourceOrigin.model_validate(source)
            resolve_source(session, researcher, project_id, origin)

    confirmation = ResearchMemoryConfirmation(
        project_id=project_id,
        request_id=body.request_id,
        researcher_id=researcher,
        version=project.memory_version,
    )
    session.add(confirmation)
    session.flush()
    for proposal in selected:
        proposal.confirmation_id = confirmation.id
    result = ConfirmationReceipt.model_validate(
        confirmation.model_dump() | {"proposal_ids": body.proposal_ids}
    )
    session.commit()
    return result
