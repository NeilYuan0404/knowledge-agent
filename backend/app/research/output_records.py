"""Project-scoped Output records shared by the editor and drafting objective."""

import re
from typing import Annotated
from uuid import UUID

from fastapi import HTTPException
from pydantic import StringConstraints
from sqlmodel import Session, col, select
from sqlmodel.sql.expression import SelectOfScalar

from app.research.models import OutputKind, ResearchOutput, ResearchOutputRevision

OutputContent = Annotated[str, StringConstraints(max_length=50000)]
OutputLanguage = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
]
OutputTitle = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
]
CITATION_MARKER = re.compile(r"\[([ML][1-9][0-9]*)\]")

DEFAULT_TITLE: dict[OutputKind, str] = {
    "protocol": "研究方案",
    "analysis_plan": "分析计划",
    "r_script": "R 脚本",
}


def require_output(
    session: Session, project_id: UUID, output_id: UUID
) -> ResearchOutput:
    output = session.get(ResearchOutput, output_id)
    if output is None or output.project_id != project_id:
        raise HTTPException(404, "Output not found")
    return output


def output_revisions(output_id: UUID) -> SelectOfScalar[ResearchOutputRevision]:
    return select(ResearchOutputRevision).where(
        ResearchOutputRevision.output_id == output_id
    )


def revisions(session: Session, output_id: UUID) -> list[ResearchOutputRevision]:
    return list(
        session.exec(
            output_revisions(output_id).order_by(
                col(ResearchOutputRevision.number).desc()
            )
        )
    )


def current_revision(history: list[ResearchOutputRevision]) -> ResearchOutputRevision:
    return next(revision for revision in history if revision.kind != "proposal")


def create_output(
    session: Session,
    project_id: UUID,
    request_id: UUID,
    kind: OutputKind,
    language: str,
    title: str,
) -> ResearchOutput:
    existing = session.exec(
        select(ResearchOutput).where(
            ResearchOutput.project_id == project_id,
            ResearchOutput.request_id == request_id,
        )
    ).first()
    if existing is not None:
        if (existing.kind, existing.language, existing.title) != (
            kind,
            language,
            title,
        ):
            raise HTTPException(409, "Request already used with different content")
        return existing
    output = ResearchOutput(
        project_id=project_id,
        request_id=request_id,
        kind=kind,
        language=language,
        title=title,
    )
    session.add(output)
    session.flush()
    session.add(
        ResearchOutputRevision(
            output_id=output.id,
            request_id=request_id,
            number=1,
            kind="researcher",
            content="",
        )
    )
    session.flush()
    return output
