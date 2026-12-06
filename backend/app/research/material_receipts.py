from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, col, select
from sqlmodel.sql.expression import SelectOfScalar

from app.api.deps import SessionDep
from app.models import get_datetime_utc
from app.research.auth import ResearcherId
from app.research.material_context import material_payload
from app.research.material_records import find_material, owned_project
from app.research.models import (
    ResearchModelAttempt,
    ResearchModelMaterialExcerpt,
    ResearchObjective,
)
from app.research.projects import require_conversation

router = APIRouter(tags=["research-materials"], prefix="/projects/{project_id}")


class DispatchExcerptView(BaseModel):
    origin_project_id: UUID
    material_id: UUID
    filename: str | None
    locator: str
    text: str | None
    grant_id: UUID


class MaterialDispatchView(BaseModel):
    objective_id: UUID
    step: str
    recipient: str
    dispatch_started_at: datetime
    in_flight: bool
    excerpts: list[DispatchExcerptView]
    payload: str | None


def read_receipt(
    session: Session, researcher: UUID, attempt: ResearchModelAttempt
) -> MaterialDispatchView:
    entries = session.exec(
        select(ResearchModelMaterialExcerpt)
        .where(ResearchModelMaterialExcerpt.attempt_id == attempt.id)
        .order_by(col(ResearchModelMaterialExcerpt.position))
    )
    excerpts = []
    texts = []
    for entry in entries:
        material = find_material(
            session, researcher, entry.origin_project_id, entry.material_id
        )
        text = None
        if material is not None:
            text = next(
                (
                    item["text"]
                    for item in material.excerpts
                    if item["locator"] == entry.locator
                ),
                None,
            )
        excerpts.append(
            DispatchExcerptView(
                origin_project_id=entry.origin_project_id,
                material_id=entry.material_id,
                filename=material.filename if material else None,
                locator=entry.locator,
                text=text if isinstance(text, str) else None,
                grant_id=entry.grant_id,
            )
        )
        if isinstance(text, str):
            texts.append(text)
    assert attempt.material_recipient is not None
    return MaterialDispatchView(
        objective_id=attempt.objective_id,
        step=attempt.step,
        recipient=attempt.material_recipient,
        dispatch_started_at=attempt.created_at,
        in_flight=attempt.finished_at is None and attempt.deadline > get_datetime_utc(),
        excerpts=excerpts,
        payload=material_payload(texts) if len(texts) == len(excerpts) else None,
    )


def receipt_attempts(project_id: UUID) -> SelectOfScalar[ResearchModelAttempt]:
    return (
        select(ResearchModelAttempt)
        .where(
            ResearchModelAttempt.project_id == project_id,
            col(ResearchModelAttempt.material_recipient).is_not(None),
        )
        .order_by(
            col(ResearchModelAttempt.created_at).desc(), col(ResearchModelAttempt.id)
        )
    )


@router.get("/material-context")
def list_material_context(
    project_id: UUID, session: SessionDep, researcher: ResearcherId
) -> list[MaterialDispatchView]:
    owned_project(session, researcher, project_id)
    return [
        read_receipt(session, researcher, attempt)
        for attempt in session.exec(receipt_attempts(project_id).limit(20)).all()
    ]


@router.get(
    "/conversations/{conversation_id}/objectives/{objective_id}/material-context"
)
def read_objective_material_context(
    project_id: UUID,
    conversation_id: UUID,
    objective_id: UUID,
    session: SessionDep,
    researcher: ResearcherId,
) -> list[MaterialDispatchView]:
    require_conversation(session, researcher, project_id, conversation_id)
    if (
        session.exec(
            select(ResearchObjective.id).where(
                ResearchObjective.project_id == project_id,
                ResearchObjective.conversation_id == conversation_id,
                ResearchObjective.id == objective_id,
            )
        ).first()
        is None
    ):
        raise HTTPException(404, "Objective not found")
    return [
        read_receipt(session, researcher, attempt)
        for attempt in session.exec(
            receipt_attempts(project_id).where(
                ResearchModelAttempt.objective_id == objective_id
            )
        ).all()
    ]
