from datetime import datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError
from sqlalchemy.orm import aliased
from sqlmodel import col, select
from sqlmodel.sql.expression import SelectOfScalar
from starlette.concurrency import run_in_threadpool

from app.api.deps import SessionDep
from app.models import get_datetime_utc
from app.research.auth import ResearcherId, SameOrigin
from app.research.models import ResearchMessage, ResearchObjective
from app.research.objective_plans import OBJECTIVES
from app.research.objective_runner import (
    ACTIVE,
    RUN_LIMIT,
    Usage,
    cancel,
    fail,
    launch,
    locked_project,
    record,
    usage,
)
from app.research.objective_steps import DiscussionOptions
from app.research.projects import MessageText, require_conversation

router = APIRouter(
    tags=["research-objectives"],
    prefix="/projects/{project_id}/conversations/{conversation_id}/objectives",
)


class ObjectiveInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    content: MessageText
    kind: str = "discussion"
    options: dict[str, JsonValue] = {}


class ObjectiveEvent(BaseModel):
    sequence: int
    kind: str
    step: str | None
    detail: str | None


class ObjectiveView(BaseModel):
    id: UUID
    previous_id: UUID | None
    kind: str
    status: str
    can_retry: bool
    provider_may_have_received_request: bool
    next_step: str | None
    events: list[ObjectiveEvent]
    failure: str | None
    retry_after: datetime | None
    usage: Usage


def retry_available(run: ResearchObjective, now: datetime) -> bool:
    return run.status == "failed" and (
        run.retry_after is None or run.retry_after <= now
    )


def view(
    session: SessionDep,
    researcher: UUID,
    run: ResearchObjective,
    *,
    latest: bool = True,
    after: int = 0,
) -> ObjectiveView:
    plan = OBJECTIVES.get(run.kind)
    return ObjectiveView(
        id=run.id,
        previous_id=run.previous_id,
        kind=run.kind,
        status=run.status,
        can_retry=latest and retry_available(run, get_datetime_utc()),
        provider_may_have_received_request=any(
            event["kind"] == "dispatching" and event["step"] not in run.results
            for event in run.events
        ),
        next_step=next(
            (step.name for step in plan.steps if step.name not in run.results), None
        )
        if plan
        else None,
        events=[ObjectiveEvent.model_validate(event) for event in run.events[after:]],
        failure=run.failure,
        retry_after=run.retry_after,
        usage=usage(session, researcher, get_datetime_utc()),
    )


def scoped_project(
    session: SessionDep, researcher: UUID, project_id: UUID, conversation_id: UUID
) -> None:
    require_conversation(session, researcher, project_id, conversation_id)
    project = locked_project(session, project_id)
    if project is None or project.owner_id != researcher:
        raise HTTPException(404, "Project not found")


def project_attempts(project_id: UUID) -> SelectOfScalar[ResearchObjective]:
    return select(ResearchObjective).where(ResearchObjective.project_id == project_id)


def latest_attempt(session: SessionDep, project_id: UUID) -> ResearchObjective | None:
    successor = aliased(ResearchObjective)
    has_successor = (
        select(successor.id)
        .where(
            successor.project_id == project_id,
            successor.previous_id == ResearchObjective.id,
        )
        .exists()
    )
    run = session.exec(
        project_attempts(project_id)
        .where(~has_successor)
        .order_by(col(ResearchObjective.created_at).desc(), col(ResearchObjective.id))
        .limit(1)
    ).first()
    if run is not None and run.status in ACTIVE and run.deadline <= get_datetime_utc():
        fail(run, "interrupted")
        session.flush()
    return run


def next_created_at(now: datetime, latest: ResearchObjective | None) -> datetime:
    if latest is not None and latest.created_at >= now:
        return latest.created_at + timedelta(microseconds=1)
    return now


def save_objective(
    project_id: UUID,
    conversation_id: UUID,
    body: ObjectiveInput,
    session: SessionDep,
    researcher: UUID,
) -> tuple[ObjectiveView, bool]:
    plan = OBJECTIVES.get(body.kind)
    if plan is None:
        raise HTTPException(422, "Unsupported objective")
    try:
        options = plan.options.model_validate(body.options).model_dump(
            mode="json", exclude_defaults=True
        )
    except ValidationError:
        raise HTTPException(422, "Invalid objective options") from None

    scoped_project(session, researcher, project_id, conversation_id)
    existing = session.exec(
        project_attempts(project_id).where(
            ResearchObjective.request_id == body.request_id
        )
    ).first()
    if existing is not None:
        if (
            existing.conversation_id != conversation_id
            or existing.previous_id is not None
            or existing.content != body.content
            or existing.kind != body.kind
            or existing.options != options
        ):
            raise HTTPException(409, "Request already used with different content")
        latest = latest_attempt(session, project_id)
        result = view(session, researcher, existing, latest=existing is latest)
        session.commit()
        return result, False

    latest = latest_attempt(session, project_id)
    if latest is not None and latest.status in (*ACTIVE, "waiting_for_input"):
        raise HTTPException(409, "An objective is already active")
    now = get_datetime_utc()
    run = ResearchObjective(
        project_id=project_id,
        conversation_id=conversation_id,
        request_id=body.request_id,
        kind=body.kind,
        content=body.content,
        options=options,
        created_at=next_created_at(now, latest),
        deadline=now + RUN_LIMIT,
        status="queued",
    )
    record(run, "queued")
    session.add(run)
    session.add(
        ResearchMessage(
            project_id=project_id,
            conversation_id=conversation_id,
            request_id=run.id,
            content=body.content,
        )
    )
    result = view(session, researcher, run)
    session.commit()
    return result, True


@router.post("", status_code=202, dependencies=[SameOrigin])
async def start_objective(
    project_id: UUID,
    conversation_id: UUID,
    body: ObjectiveInput,
    session: SessionDep,
    researcher: ResearcherId,
) -> ObjectiveView:
    result, created = await run_in_threadpool(
        save_objective, project_id, conversation_id, body, session, researcher
    )
    if created:
        launch(project_id, result.id)
    return result


def objective_by_id(
    session: SessionDep, project_id: UUID, conversation_id: UUID, objective_id: UUID
) -> ResearchObjective:
    run = session.exec(
        project_attempts(project_id).where(
            ResearchObjective.id == objective_id,
            ResearchObjective.conversation_id == conversation_id,
        )
    ).first()
    if run is None:
        raise HTTPException(404, "Objective not found")
    if run.status in ACTIVE and run.deadline <= get_datetime_utc():
        fail(run, "interrupted")
        session.flush()
    return run


@router.get("/{objective_id}")
def read_objective(
    project_id: UUID,
    conversation_id: UUID,
    objective_id: UUID,
    session: SessionDep,
    researcher: ResearcherId,
    after: Annotated[int, Query(ge=0)] = 0,
) -> ObjectiveView:
    scoped_project(session, researcher, project_id, conversation_id)
    run = objective_by_id(session, project_id, conversation_id, objective_id)
    result = view(
        session,
        researcher,
        run,
        latest=run is latest_attempt(session, project_id),
        after=after,
    )
    session.commit()
    return result


def save_stop(
    project_id: UUID,
    conversation_id: UUID,
    objective_id: UUID,
    session: SessionDep,
    researcher: UUID,
) -> ObjectiveView:
    scoped_project(session, researcher, project_id, conversation_id)
    run = objective_by_id(session, project_id, conversation_id, objective_id)
    if run.status in (*ACTIVE, "waiting_for_input"):
        run.status = "stopped"
        run.failure = None
        record(run, "stopped")
    result = view(session, researcher, run)
    session.commit()
    return result


@router.post("/{objective_id}/stop", dependencies=[SameOrigin])
async def stop_objective(
    project_id: UUID,
    conversation_id: UUID,
    objective_id: UUID,
    session: SessionDep,
    researcher: ResearcherId,
) -> ObjectiveView:
    result = await run_in_threadpool(
        save_stop, project_id, conversation_id, objective_id, session, researcher
    )
    if result.status == "stopped":
        cancel(objective_id)
    return result


class RepeatObjectiveInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID


class ResumeObjectiveInput(RepeatObjectiveInput):
    content: MessageText
    options: DiscussionOptions | None = None


def save_continuation(
    project_id: UUID,
    conversation_id: UUID,
    objective_id: UUID,
    body: RepeatObjectiveInput | ResumeObjectiveInput,
    session: SessionDep,
    researcher: UUID,
) -> tuple[ObjectiveView, bool]:
    scoped_project(session, researcher, project_id, conversation_id)
    previous = objective_by_id(session, project_id, conversation_id, objective_id)
    latest = latest_attempt(session, project_id)
    options = previous.options
    follow_up = previous.follow_up
    resume = isinstance(body, ResumeObjectiveInput)
    if isinstance(body, ResumeObjectiveInput):
        if previous.kind != "discussion":
            raise HTTPException(
                409, "Stop this objective and start it with updated options"
            )
        follow_up = body.content
        if body.options is not None:
            options = body.options.model_dump(mode="json", exclude_defaults=True)
    existing = session.exec(
        project_attempts(project_id).where(
            ResearchObjective.request_id == body.request_id
        )
    ).first()
    if existing is not None:
        if (
            existing.previous_id != previous.id
            or existing.follow_up != follow_up
            or existing.options != options
        ):
            raise HTTPException(409, "Request already used with different content")
        return view(session, researcher, existing, latest=existing is latest), False

    now = get_datetime_utc()
    eligible = (
        previous.status == "waiting_for_input"
        if resume
        else retry_available(previous, now)
    )
    successor = session.exec(
        project_attempts(project_id).where(ResearchObjective.previous_id == previous.id)
    ).first()
    if successor is not None or previous is not latest or not eligible:
        raise HTTPException(409, "Objective cannot be resumed")

    run = ResearchObjective(
        project_id=project_id,
        conversation_id=conversation_id,
        request_id=body.request_id,
        previous_id=previous.id,
        kind=previous.kind,
        content=previous.content,
        follow_up=follow_up,
        options=options,
        results=previous.results,
        created_at=next_created_at(now, latest),
        deadline=now + RUN_LIMIT,
        status="queued",
    )
    for event in previous.events:
        if event["kind"] == "step_completed":
            run.events = [*run.events, {**event, "sequence": len(run.events) + 1}]
    record(run, "queued")
    session.add(run)
    if isinstance(body, ResumeObjectiveInput):
        session.add(
            ResearchMessage(
                project_id=project_id,
                conversation_id=conversation_id,
                request_id=run.id,
                content=body.content,
            )
        )
    result = view(session, researcher, run)
    session.commit()
    return result, True


@router.post("/{objective_id}/retry", status_code=202, dependencies=[SameOrigin])
async def retry_objective(
    project_id: UUID,
    conversation_id: UUID,
    objective_id: UUID,
    body: RepeatObjectiveInput,
    session: SessionDep,
    researcher: ResearcherId,
) -> ObjectiveView:
    result, created = await run_in_threadpool(
        save_continuation,
        project_id,
        conversation_id,
        objective_id,
        body,
        session,
        researcher,
    )
    if created:
        launch(project_id, result.id)
    return result


@router.post("/{objective_id}/resume", status_code=202, dependencies=[SameOrigin])
async def resume_objective(
    project_id: UUID,
    conversation_id: UUID,
    objective_id: UUID,
    body: ResumeObjectiveInput,
    session: SessionDep,
    researcher: ResearcherId,
) -> ObjectiveView:
    result, created = await run_in_threadpool(
        save_continuation,
        project_id,
        conversation_id,
        objective_id,
        body,
        session,
        researcher,
    )
    if created:
        launch(project_id, result.id)
    return result


class ObjectiveWorkspaceView(BaseModel):
    latest: ObjectiveView | None
    usage: Usage


@router.get("")
def read_objective_workspace(
    project_id: UUID,
    conversation_id: UUID,
    session: SessionDep,
    researcher: ResearcherId,
) -> ObjectiveWorkspaceView:
    scoped_project(session, researcher, project_id, conversation_id)
    run = latest_attempt(session, project_id)
    latest = (
        view(session, researcher, run)
        if run is not None and run.conversation_id == conversation_id
        else None
    )
    result = ObjectiveWorkspaceView(
        latest=latest,
        usage=latest.usage
        if latest
        else usage(session, researcher, get_datetime_utc()),
    )
    session.commit()
    return result
