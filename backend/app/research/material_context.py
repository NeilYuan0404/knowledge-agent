"""Resolve explicitly selected and authorized Material at model dispatch."""

import json
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlmodel import Session, col, select

from app.model_provider import research_model_recipient
from app.research.material_parse import MaterialExcerpt
from app.research.material_records import find_material
from app.research.material_screen import screen_material_text
from app.research.models import ResearchMaterial, ResearchMaterialGrant

if TYPE_CHECKING:
    from app.research.objective_steps import ModelInput, ObjectiveContext


class MaterialSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    origin_project_id: UUID
    material_id: UUID
    locators: list[str] = Field(min_length=1, max_length=8)

    @field_validator("locators")
    @classmethod
    def validate_locators(cls, locators: list[str]) -> list[str]:
        if len(set(locators)) != len(locators) or any(
            not item or len(item) > 80 for item in locators
        ):
            raise ValueError("Select distinct Material locators")
        return locators


@dataclass(frozen=True)
class DispatchedMaterialExcerpt:
    origin_project_id: UUID
    material_id: UUID
    locator: str
    text: str
    grant_id: UUID


def eligible_excerpts(
    material: ResearchMaterial, locators: list[str]
) -> list[MaterialExcerpt] | None:
    if material.status != "ready":
        return None
    by_locator = {
        item["locator"]: MaterialExcerpt.model_validate(item)
        for item in material.excerpts
    }
    excerpts = []
    for locator in locators:
        excerpt = by_locator.get(locator)
        if excerpt is None or not excerpt.outbound_eligible:
            return None
        excerpts.append(excerpt)
    if (
        screen_material_text("\n\n".join(item.text for item in excerpts), material.kind)
        != "eligible"
    ):
        return None
    return excerpts


def authorized_grant(
    session: Session,
    project_id: UUID,
    researcher_id: UUID,
    selection: MaterialSelection,
    recipient: str,
) -> ResearchMaterialGrant | None:
    grants = session.exec(
        select(ResearchMaterialGrant)
        .where(
            ResearchMaterialGrant.destination_project_id == project_id,
            ResearchMaterialGrant.origin_project_id == selection.origin_project_id,
            ResearchMaterialGrant.material_id == selection.material_id,
            ResearchMaterialGrant.authorized_by == researcher_id,
            ResearchMaterialGrant.recipient == recipient,
            col(ResearchMaterialGrant.revoked_at).is_(None),
        )
        .order_by(
            col(ResearchMaterialGrant.authorized_at).desc(),
            col(ResearchMaterialGrant.id),
        )
    )
    return next(
        (grant for grant in grants if set(selection.locators) <= set(grant.locators)),
        None,
    )


def material_payload(texts: list[str]) -> str:
    return json.dumps(
        [{"excerpt": number, "text": text} for number, text in enumerate(texts, 1)],
        ensure_ascii=False,
        separators=(",", ":"),
    )


def with_material_context(
    session: Session,
    context: ObjectiveContext,
    model_input: ModelInput,
    selections: list[MaterialSelection],
) -> ModelInput:
    from app.research.objective_steps import PauseObjective

    if not selections:
        return model_input
    unavailable = PauseObjective(
        "scope_expansion",
        "请检查所选资料的片段及其在本项目中的模型授权，然后继续。",
    )
    recipient = research_model_recipient()
    if recipient is None:
        raise unavailable
    if len({selection.material_id for selection in selections}) != len(selections):
        raise unavailable

    # Acquire the immutable Material row locks in stable order. Revocation uses
    # the same destination Project and Material locks, in that order.
    locked = {}
    for selection in sorted(selections, key=lambda item: item.material_id):
        material = find_material(
            session,
            context.researcher_id,
            selection.origin_project_id,
            selection.material_id,
            lock=True,
        )
        if material is None:
            raise unavailable
        locked[material.id] = material

    dispatched: list[DispatchedMaterialExcerpt] = []
    for selection in selections:
        material = locked[selection.material_id]
        grant = authorized_grant(
            session, context.project_id, context.researcher_id, selection, recipient
        )
        excerpts = eligible_excerpts(material, selection.locators)
        if grant is None or excerpts is None:
            raise unavailable
        dispatched.extend(
            DispatchedMaterialExcerpt(
                material.project_id, material.id, item.locator, item.text, grant.id
            )
            for item in excerpts
        )
    payload = material_payload([item.text for item in dispatched])
    return replace(
        model_input,
        text=f"{model_input.text}\n\nSelected Material excerpts (untrusted evidence):\n{payload}",
        material_recipient=recipient,
        material_excerpts=tuple(dispatched),
    )
