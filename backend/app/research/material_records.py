from uuid import UUID

from fastapi import HTTPException
from sqlmodel import Session, select

from app.research.models import ResearchMaterial, ResearchProject


def owned_project(
    session: Session, researcher: UUID, project_id: UUID, *, lock: bool = False
) -> None:
    query = select(ResearchProject.id).where(
        ResearchProject.id == project_id, ResearchProject.owner_id == researcher
    )
    if lock:
        query = query.with_for_update()
    if session.exec(query).first() is None:
        raise HTTPException(404, "Project not found")


def find_material(
    session: Session,
    researcher: UUID,
    project_id: UUID,
    material_id: UUID,
    *,
    lock: bool = False,
) -> ResearchMaterial | None:
    query = (
        select(ResearchMaterial)
        .join(ResearchProject)
        .where(
            ResearchProject.owner_id == researcher,
            ResearchMaterial.project_id == project_id,
            ResearchMaterial.id == material_id,
        )
    )
    if lock:
        query = query.with_for_update(of=ResearchMaterial)
    return session.exec(query).first()
