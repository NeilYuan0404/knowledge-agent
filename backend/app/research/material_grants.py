from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, col, select

from app.api.deps import SessionDep
from app.model_provider import research_model_recipient
from app.models import get_datetime_utc
from app.research.auth import ResearcherId, SameOrigin
from app.research.material_context import MaterialSelection, eligible_excerpts
from app.research.material_records import find_material, owned_project
from app.research.models import (
    ResearchMaterialGrant,
    ResearchModelAttempt,
    ResearchModelMaterialExcerpt,
)

router = APIRouter(
    tags=["research-materials"], prefix="/projects/{project_id}/material-grants"
)


class GrantInput(MaterialSelection):
    request_id: UUID
    recipient: str = Field(max_length=320)


class GrantView(MaterialSelection):
    id: UUID
    destination_project_id: UUID
    recipient: str
    authorized_at: datetime
    revoked_at: datetime | None
    in_flight: bool


class GrantsView(BaseModel):
    recipient: str | None
    grants: list[GrantView]


def grant_view(grant: ResearchMaterialGrant, in_flight: bool) -> GrantView:
    return GrantView(
        id=grant.id,
        destination_project_id=grant.destination_project_id,
        origin_project_id=grant.origin_project_id,
        material_id=grant.material_id,
        locators=grant.locators,
        recipient=grant.recipient,
        authorized_at=grant.authorized_at,
        revoked_at=grant.revoked_at,
        in_flight=in_flight,
    )


def active_dispatch_grants(session: Session, project_id: UUID) -> set[UUID]:
    return set(
        session.exec(
            select(ResearchModelMaterialExcerpt.grant_id)
            .join(ResearchModelAttempt)
            .where(
                ResearchModelAttempt.project_id == project_id,
                col(ResearchModelAttempt.finished_at).is_(None),
                ResearchModelAttempt.deadline > get_datetime_utc(),
            )
        )
    )


@router.get("")
def list_material_grants(
    project_id: UUID, session: SessionDep, researcher: ResearcherId
) -> GrantsView:
    owned_project(session, researcher, project_id)
    in_flight = active_dispatch_grants(session, project_id)
    grants = session.exec(
        select(ResearchMaterialGrant)
        .where(ResearchMaterialGrant.destination_project_id == project_id)
        .order_by(
            col(ResearchMaterialGrant.authorized_at).desc(),
            col(ResearchMaterialGrant.id),
        )
    )
    return GrantsView(
        recipient=research_model_recipient(),
        grants=[grant_view(grant, grant.id in in_flight) for grant in grants],
    )


@router.post("", status_code=201, dependencies=[SameOrigin])
def grant_material(
    project_id: UUID, body: GrantInput, session: SessionDep, researcher: ResearcherId
) -> GrantView:
    owned_project(session, researcher, project_id, lock=True)
    material = find_material(
        session, researcher, body.origin_project_id, body.material_id, lock=True
    )
    if material is None:
        raise HTTPException(404, "Material not found")
    grant = session.exec(
        select(ResearchMaterialGrant).where(
            ResearchMaterialGrant.destination_project_id == project_id,
            ResearchMaterialGrant.request_id == body.request_id,
        )
    ).first()
    if grant is not None:
        if (
            grant.origin_project_id != body.origin_project_id
            or grant.material_id != body.material_id
            or grant.locators != body.locators
            or grant.recipient != body.recipient
        ):
            raise HTTPException(
                409, "Request already used with a different authorization"
            )
        return grant_view(
            grant, grant.id in active_dispatch_grants(session, project_id)
        )
    if body.recipient != research_model_recipient():
        raise HTTPException(409, "The model recipient has changed")
    if eligible_excerpts(material, body.locators) is None:
        raise HTTPException(
            422, "The selected excerpts are ineligible for external AI use"
        )
    existing = session.exec(
        select(ResearchMaterialGrant).where(
            ResearchMaterialGrant.destination_project_id == project_id,
            ResearchMaterialGrant.material_id == body.material_id,
            ResearchMaterialGrant.recipient == body.recipient,
            col(ResearchMaterialGrant.revoked_at).is_(None),
        )
    )
    if any(set(grant.locators) == set(body.locators) for grant in existing):
        raise HTTPException(409, "These excerpts already have an active authorization")

    grant = ResearchMaterialGrant(
        destination_project_id=project_id,
        request_id=body.request_id,
        origin_project_id=body.origin_project_id,
        material_id=body.material_id,
        locators=body.locators,
        recipient=body.recipient,
        authorized_by=researcher,
    )
    session.add(grant)
    result = grant_view(grant, False)
    session.commit()
    return result


@router.post("/{grant_id}/revoke", dependencies=[SameOrigin])
def revoke_material_grant(
    project_id: UUID, grant_id: UUID, session: SessionDep, researcher: ResearcherId
) -> GrantView:
    owned_project(session, researcher, project_id, lock=True)
    grant = session.exec(
        select(ResearchMaterialGrant).where(
            ResearchMaterialGrant.destination_project_id == project_id,
            ResearchMaterialGrant.id == grant_id,
        )
    ).first()
    if grant is None:
        raise HTTPException(404, "Material authorization not found")
    find_material(
        session, researcher, grant.origin_project_id, grant.material_id, lock=True
    )
    if grant.revoked_at is None:
        grant.revoked_at = get_datetime_utc()
    result = grant_view(grant, grant.id in active_dispatch_grants(session, project_id))
    session.commit()
    return result
