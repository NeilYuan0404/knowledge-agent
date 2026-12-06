from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlmodel import col, select
from sqlmodel.sql.expression import Select, SelectOfScalar

from app.api.deps import SessionDep
from app.research.auth import ResearcherId, SameOrigin
from app.research.models import (
    ResearchAccount,
    ResearchConversation,
    ResearchMessage,
    ResearchProject,
)

router = APIRouter(tags=["research-projects"], prefix="/projects")

Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
]
MessageText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12000)
]


class ProjectInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    title: Title
    question: MessageText


class ProjectView(BaseModel):
    id: UUID
    title: str
    conversation_id: UUID


class MessageInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    content: MessageText


class MessageView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    content: str
    author: str


class ConversationView(BaseModel):
    id: UUID
    messages: list[MessageView]


def project_query(owner_id: UUID) -> Select[tuple[ResearchProject, UUID]]:
    return (
        select(ResearchProject, ResearchConversation.id)
        .join(ResearchConversation)
        .where(ResearchProject.owner_id == owner_id)
    )


def message_query(
    project_id: UUID, conversation_id: UUID
) -> SelectOfScalar[ResearchMessage]:
    return select(ResearchMessage).where(
        ResearchMessage.project_id == project_id,
        ResearchMessage.conversation_id == conversation_id,
    )


@router.get("")
def list_projects(session: SessionDep, researcher: ResearcherId) -> list[ProjectView]:
    projects = session.exec(
        project_query(researcher).order_by(
            col(ResearchProject.created_at).desc(), col(ResearchProject.id)
        )
    )
    return [
        ProjectView(id=project.id, title=project.title, conversation_id=conversation_id)
        for project, conversation_id in projects
    ]


@router.get("/{project_id}")
def read_project(
    project_id: UUID, session: SessionDep, researcher: ResearcherId
) -> ProjectView:
    result = session.exec(
        project_query(researcher).where(ResearchProject.id == project_id)
    ).first()
    if result is None:
        raise HTTPException(404, "Project not found")
    project, conversation_id = result
    return ProjectView(
        id=project.id, title=project.title, conversation_id=conversation_id
    )


@router.post("", status_code=201, dependencies=[SameOrigin])
def create_project(
    body: ProjectInput, session: SessionDep, researcher: ResearcherId
) -> ProjectView:
    # Serialize retries of Project creation for this Researcher.
    session.exec(
        select(ResearchAccount)
        .where(ResearchAccount.user_id == researcher)
        .with_for_update()
    ).one()
    existing = session.exec(
        project_query(researcher).where(ResearchProject.request_id == body.request_id)
    ).first()
    if existing is not None:
        project, conversation_id = existing
        opening = session.exec(
            message_query(project.id, conversation_id)
            .order_by(col(ResearchMessage.id))
            .limit(1)
        ).one()
        if project.title != body.title or opening.content != body.question:
            raise HTTPException(409, "Request already used with different content")
        return ProjectView(
            id=project.id, title=project.title, conversation_id=conversation_id
        )

    project = ResearchProject(
        owner_id=researcher, title=body.title, request_id=body.request_id
    )
    session.add(project)
    session.flush()
    conversation = ResearchConversation(project_id=project.id)
    session.add(conversation)
    session.flush()
    session.add(
        ResearchMessage(
            project_id=project.id,
            conversation_id=conversation.id,
            content=body.question,
            request_id=uuid4(),
        )
    )
    result = ProjectView(
        id=project.id, title=project.title, conversation_id=conversation.id
    )
    session.commit()
    return result


def require_conversation(
    session: SessionDep,
    researcher: UUID,
    project_id: UUID,
    conversation_id: UUID,
    *,
    lock: bool = False,
) -> None:
    query = (
        select(ResearchConversation.id)
        .join(ResearchProject)
        .where(
            ResearchProject.owner_id == researcher,
            ResearchConversation.project_id == project_id,
            ResearchConversation.id == conversation_id,
        )
    )
    if lock:
        query = query.with_for_update(of=ResearchConversation)
    if session.exec(query).first() is None:
        raise HTTPException(404, "Conversation not found")


@router.get("/{project_id}/conversations/{conversation_id}")
def read_conversation(
    project_id: UUID,
    conversation_id: UUID,
    session: SessionDep,
    researcher: ResearcherId,
) -> ConversationView:
    require_conversation(session, researcher, project_id, conversation_id)
    messages = session.exec(
        message_query(project_id, conversation_id).order_by(col(ResearchMessage.id))
    )
    return ConversationView(
        id=conversation_id,
        messages=[MessageView.model_validate(message) for message in messages],
    )


@router.post(
    "/{project_id}/conversations/{conversation_id}/messages",
    status_code=201,
    dependencies=[SameOrigin],
)
def append_message(
    project_id: UUID,
    conversation_id: UUID,
    body: MessageInput,
    session: SessionDep,
    researcher: ResearcherId,
) -> MessageView:
    require_conversation(session, researcher, project_id, conversation_id, lock=True)
    existing = session.exec(
        message_query(project_id, conversation_id).where(
            ResearchMessage.request_id == body.request_id
        )
    ).first()
    if existing is not None:
        if existing.content != body.content:
            raise HTTPException(409, "Request already used with different content")
        return MessageView.model_validate(existing)

    message = ResearchMessage(
        project_id=project_id, conversation_id=conversation_id, **body.model_dump()
    )
    session.add(message)
    session.flush()
    result = MessageView.model_validate(message)
    session.commit()
    return result
