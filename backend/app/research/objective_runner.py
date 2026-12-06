"""Durable progress and guarded writes for an objective attempt."""

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy import func
from sqlmodel import Session, col, select
from starlette.concurrency import run_in_threadpool

from app.core.db import engine
from app.model_provider import (
    ProviderError,
    complete_research_step,
    research_provider_is_configured,
)
from app.models import User, get_datetime_utc
from app.research.models import (
    ResearchModelAttempt,
    ResearchModelMaterialExcerpt,
    ResearchObjective,
    ResearchProject,
)
from app.research.objective_plans import OBJECTIVES
from app.research.objective_steps import (
    ModelInput,
    ObjectiveContext,
    ObjectiveStep,
    PauseObjective,
    ReadOnlyError,
    ReadOnlyInput,
    StepResult,
)

ACTIVE = ("queued", "running")
ATTEMPT_TOKENS = 4000
DAILY_ATTEMPTS = 15
DAILY_TOKENS = ATTEMPT_TOKENS * DAILY_ATTEMPTS
RUN_LIMIT = timedelta(seconds=90)
# Serializes shared provider allowance and the global in-flight slot.
_PROVIDER_LOCK = 49722929
_tasks: dict[UUID, asyncio.Task[None]] = {}
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Usage:
    remaining_attempts: int
    remaining_tokens: int
    reset_at: datetime


def locked_project(session: Session, project_id: UUID) -> ResearchProject | None:
    return session.exec(
        select(ResearchProject)
        .where(ResearchProject.id == project_id)
        .with_for_update()
    ).first()


def record(
    run: ResearchObjective,
    kind: str,
    *,
    step: str | None = None,
    detail: str | None = None,
) -> None:
    run.events = [
        *run.events,
        {
            "sequence": len(run.events) + 1,
            "kind": kind,
            "step": step,
            "detail": detail,
        },
    ]


def fail(
    run: ResearchObjective, reason: str, retry_after: datetime | None = None
) -> None:
    run.status = "failed"
    run.failure = reason
    run.retry_after = retry_after
    record(run, "failed", detail=reason)


def usage(session: Session, researcher_id: UUID, now: datetime) -> Usage:
    start = datetime.combine(now.date(), time.min, tzinfo=now.tzinfo)
    calls, tokens = session.exec(
        select(
            func.count(col(ResearchModelAttempt.id)),
            func.coalesce(func.sum(col(ResearchModelAttempt.tokens)), 0),
        ).where(
            ResearchModelAttempt.researcher_id == researcher_id,
            ResearchModelAttempt.created_at >= start,
        )
    ).one()
    return Usage(
        max(0, DAILY_ATTEMPTS - calls),
        max(0, DAILY_TOKENS - tokens),
        start + timedelta(days=1),
    )


def reserve(
    session: Session, project: ResearchProject, run: ResearchObjective, step: str
) -> ResearchModelAttempt | None:
    session.exec(select(func.pg_advisory_xact_lock(_PROVIDER_LOCK)))
    now = get_datetime_utc()
    allowance = usage(session, project.owner_id, now)
    if not allowance.remaining_attempts or allowance.remaining_tokens < ATTEMPT_TOKENS:
        fail(run, "quota_exhausted", allowance.reset_at)
        return None
    live = session.exec(
        select(ResearchModelAttempt).where(
            col(ResearchModelAttempt.finished_at).is_(None),
            ResearchModelAttempt.deadline > now,
        )
    ).first()
    if live is not None:
        fail(run, "provider_busy")
        return None

    # The approved rehearsal allows at most 8,000 tokens per rolling minute.
    allocations = session.exec(
        select(ResearchModelAttempt)
        .where(ResearchModelAttempt.created_at > now - timedelta(minutes=1))
        .order_by(col(ResearchModelAttempt.created_at))
    ).all()
    if (
        len(allocations) >= 30
        or sum(attempt.tokens for attempt in allocations) + ATTEMPT_TOKENS > 8000
    ):
        fail(run, "rate_limited", allocations[-1].created_at + timedelta(minutes=1))
        return None

    attempt = ResearchModelAttempt(
        project_id=run.project_id,
        objective_id=run.id,
        researcher_id=project.owner_id,
        step=step,
        deadline=run.deadline,
        tokens=ATTEMPT_TOKENS,
    )
    session.add(attempt)
    record(run, "dispatching", step=step)
    return attempt


def step_context(run: ResearchObjective, researcher_id: UUID) -> ObjectiveContext:
    return ObjectiveContext(
        objective_id=run.id,
        project_id=run.project_id,
        conversation_id=run.conversation_id,
        researcher_id=researcher_id,
        content=run.content,
        follow_up=run.follow_up,
        options=OBJECTIVES[run.kind].options.model_validate(run.options),
        results=run.results,
    )


def save_step(
    session: Session,
    run: ResearchObjective,
    step: ObjectiveStep,
    context: ObjectiveContext,
    result: StepResult,
) -> None:
    if step.commit is not None:
        step.commit(session, context, result)
    run.results = {**run.results, step.name: result.value}
    record(run, "step_completed", step=step.name, detail=result.detail)


def project_and_run(
    session: Session, project_id: UUID, run_id: UUID
) -> tuple[ResearchProject, ResearchObjective] | None:
    project = locked_project(session, project_id)
    run = session.get(ResearchObjective, run_id)
    if project is None or run is None or run.project_id != project.id:
        return None
    return project, run


@dataclass(frozen=True)
class Dispatch:
    attempt_id: UUID | None
    prepared: ModelInput | ReadOnlyInput
    step: ObjectiveStep
    deadline: datetime


def pause(run: ResearchObjective, decision: PauseObjective) -> None:
    run.status = "waiting_for_input"
    run.failure = decision.reason
    record(run, "waiting_for_input", detail=decision.question)


def prepare_step(project_id: UUID, run_id: UUID) -> Dispatch | Literal[True] | None:
    with Session(engine) as session:
        pair = project_and_run(session, project_id, run_id)
        if pair is None:
            return None
        project, run = pair
        if run.status not in ACTIVE:
            return None
        owner = session.get(User, project.owner_id)
        if run.deadline <= get_datetime_utc() or owner is None or not owner.is_active:
            fail(run, "interrupted")
            session.commit()
            return None
        if run.status == "queued":
            run.status = "running"
            record(run, "running")
        for step in OBJECTIVES[run.kind].steps:
            if step.name in run.results:
                continue
            context = step_context(run, project.owner_id)
            try:
                prepared = step.prepare(session, context)
                if isinstance(prepared, StepResult):
                    save_step(session, run, step, context, prepared)
                    session.commit()
                    return True
                if isinstance(prepared, ReadOnlyInput):
                    record(run, "reading", step=step.name)
                    external_read = Dispatch(None, prepared, step, run.deadline)
                    session.commit()
                    return external_read
                if (
                    len(prepared.system_prompt.encode()) + len(prepared.text.encode())
                    > 2250
                ):
                    raise PauseObjective(
                        "missing_information",
                        "Use a shorter objective or select fewer excerpts.",
                    )
                if not research_provider_is_configured():
                    fail(run, "provider_unavailable")
                    session.commit()
                    return None
                attempt = reserve(session, project, run, step.name)
                if attempt is not None and prepared.material_excerpts:
                    attempt.material_recipient = prepared.material_recipient
                    session.flush()
                    session.add_all(
                        [
                            ResearchModelMaterialExcerpt(
                                attempt_id=attempt.id,
                                position=position,
                                origin_project_id=excerpt.origin_project_id,
                                material_id=excerpt.material_id,
                                locator=excerpt.locator,
                                grant_id=excerpt.grant_id,
                            )
                            for position, excerpt in enumerate(
                                prepared.material_excerpts
                            )
                        ]
                    )
            except PauseObjective as decision:
                pause(run, decision)
                session.commit()
                return None
            dispatch = (
                Dispatch(attempt.id, prepared, step, run.deadline)
                if attempt is not None
                else None
            )
            session.commit()
            return dispatch
        run.status = "completed"
        record(run, "completed")
        session.commit()
        return None


def finish_step(
    project_id: UUID,
    run_id: UUID,
    dispatch: Dispatch,
    result: StepResult | PauseObjective | ProviderError | ReadOnlyError | None,
    tokens: int | None,
) -> bool:
    with Session(engine) as session:
        pair = project_and_run(session, project_id, run_id)
        if pair is None:
            return False
        project, run = pair
        if dispatch.attempt_id is not None:
            attempt = session.get(ResearchModelAttempt, dispatch.attempt_id)
            if attempt is not None:
                attempt.finished_at = get_datetime_utc()
                if tokens is not None and tokens > 0:
                    attempt.tokens = tokens
        if run.status != "running":
            session.commit()
            return False

        owner = session.get(User, project.owner_id)
        if owner is None or not owner.is_active or run.deadline <= get_datetime_utc():
            fail(run, "interrupted")
        elif isinstance(result, StepResult):
            save_step(
                session, run, dispatch.step, step_context(run, project.owner_id), result
            )
        elif isinstance(result, PauseObjective):
            pause(run, result)
        elif isinstance(result, ProviderError):
            if result.status == 429:
                fail(
                    run,
                    "rate_limited",
                    result.retry_after or get_datetime_utc() + timedelta(minutes=1),
                )
            else:
                fail(run, "provider_failure")
        elif isinstance(result, ReadOnlyError):
            if dispatch.step.commit_read_failure is not None:
                dispatch.step.commit_read_failure(
                    session, step_context(run, project.owner_id), result
                )
            fail(run, "read_failed", result.retry_after)
        else:
            fail(run, "interrupted")
        session.commit()
        return isinstance(result, StepResult)


def mark_interrupted(project_id: UUID, run_id: UUID) -> None:
    with Session(engine) as session:
        pair = project_and_run(session, project_id, run_id)
        if pair is None:
            return
        _, run = pair
        if run.status in ACTIVE:
            fail(run, "interrupted")
            session.commit()


def still_running(project_id: UUID, run_id: UUID) -> bool:
    with Session(engine) as session:
        run = session.get(ResearchObjective, run_id)
        return (
            run is not None and run.project_id == project_id and run.status == "running"
        )


async def read_with_backoff(
    project_id: UUID, run_id: UUID, prepared: ReadOnlyInput
) -> StepResult | None:
    for delay in (0.25, 0.5, None):
        if not await run_in_threadpool(still_running, project_id, run_id):
            return None
        try:
            return await prepared.fetch()
        except ReadOnlyError as error:
            if not error.retryable or delay is None:
                raise
            await asyncio.sleep(delay)
    return None


async def execute(project_id: UUID, run_id: UUID) -> None:
    try:
        while dispatch := await run_in_threadpool(prepare_step, project_id, run_id):
            if dispatch is True:
                continue
            result: (
                StepResult | PauseObjective | ProviderError | ReadOnlyError | None
            ) = None
            tokens = None
            try:
                remaining = (dispatch.deadline - get_datetime_utc()).total_seconds()
                async with asyncio.timeout(remaining):
                    if isinstance(dispatch.prepared, ReadOnlyInput):
                        result = await read_with_backoff(
                            project_id, run_id, dispatch.prepared
                        )
                    else:
                        completion = await complete_research_step(
                            dispatch.prepared.system_prompt,
                            dispatch.prepared.text,
                            expected_recipient=dispatch.prepared.material_recipient,
                        )
                        tokens = completion.tokens
                        result = dispatch.step.interpret(completion.text)
            except ProviderError as error:
                result = error
                if tokens is None:
                    tokens = error.tokens
            except (PauseObjective, ReadOnlyError) as error:
                result = error
            except TimeoutError:
                pass
            finally:
                advanced = await run_in_threadpool(
                    finish_step, project_id, run_id, dispatch, result, tokens
                )
            if not advanced:
                return
    except Exception as error:
        # A DB or adapter exception can include prompts in its exception message.
        logger.error(
            "Research objective %s interrupted (%s)", run_id, type(error).__name__
        )
        await run_in_threadpool(mark_interrupted, project_id, run_id)


def launch(project_id: UUID, run_id: UUID) -> None:
    task = asyncio.create_task(execute(project_id, run_id))
    _tasks[run_id] = task
    task.add_done_callback(lambda _: _tasks.pop(run_id, None))


def cancel(run_id: UUID) -> None:
    task = _tasks.get(run_id)
    if task is not None and not task.done():
        task.get_loop().call_soon_threadsafe(task.cancel)
