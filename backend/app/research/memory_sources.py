"""Resolve origins against the Project's current Materials and literature."""

from importlib import import_module
from types import ModuleType
from typing import Annotated, Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlmodel import Session

SourceKind = Literal["material", "literature"]
Locator = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)
]


class SourceOrigin(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: SourceKind
    source_id: UUID
    locator: Locator | None = None


class SourceView(SourceOrigin):
    title: str | None = None
    url: str | None = None
    access_level: str | None = None
    excerpt: str | None = None
    available: bool = True


class SourceOption(BaseModel):
    kind: SourceKind
    source_id: UUID
    title: str
    locators: list[str]
    access_level: str


def source_module(name: str) -> ModuleType | None:
    # Material and literature lookups arrive from their separately merged slices.
    module = f"app.research.{name}"
    try:
        return import_module(module)
    except ModuleNotFoundError as error:
        if error.name != module:
            raise
        return None


def available_sources(
    session: Session, researcher: UUID, project_id: UUID
) -> list[SourceOption]:
    options: list[SourceOption] = []
    materials = source_module("materials")
    if materials:
        options.extend(
            SourceOption(
                kind="material",
                source_id=material.id,
                title=material.filename,
                locators=[excerpt.locator for excerpt in material.excerpts],
                access_level=material.status,
            )
            for material in materials.list_materials(project_id, session, researcher)
            if material.excerpts
        )
    literature = source_module("literature")
    if literature:
        options.extend(
            SourceOption(
                kind="literature",
                source_id=source.id,
                title=source.title,
                locators=source.locators,
                access_level=source.access_level,
            )
            for search in literature.list_literature_searches(
                project_id, session, researcher
            )
            for source in search.sources
        )
    return options


def resolve_source(
    session: Session, researcher: UUID, project_id: UUID, origin: SourceOrigin
) -> SourceView:
    if origin.kind == "material":
        materials = source_module("material_records")
        if materials is None:
            raise HTTPException(404, "Material Source not found")
        material = materials.find_material(
            session, researcher, project_id, origin.source_id
        )
        if material is None:
            raise HTTPException(404, "Material Source not found")
        for excerpt in material.excerpts:
            if excerpt["locator"] == origin.locator:
                return SourceView(
                    **origin.model_dump(),
                    title=material.filename,
                    access_level=material.status,
                    excerpt=str(excerpt["text"]),
                )
        raise HTTPException(422, "Select an inspected location within this Material")

    literature = source_module("literature")
    if literature is None:
        raise HTTPException(404, "Literature Source not found")
    source = literature.require_literature_source(session, project_id, origin.source_id)
    if origin.locator is not None and origin.locator not in source.locators:
        raise HTTPException(422, "Select an inspected location within this Source")
    return SourceView(
        **origin.model_dump(),
        title=source.title,
        url=source.url,
        access_level=source.access_level,
        excerpt=source.excerpt if origin.locator == source.excerpt_locator else None,
    )


def source_view(
    session: Session, researcher: UUID, project_id: UUID, origin: SourceOrigin
) -> SourceView:
    try:
        return resolve_source(session, researcher, project_id, origin)
    except HTTPException as error:
        if error.status_code not in (404, 422):
            raise
        return SourceView(**origin.model_dump(), available=False)
