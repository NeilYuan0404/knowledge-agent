from hashlib import sha256
from pathlib import PurePath
from typing import Annotated, cast
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, JsonValue
from sqlmodel import col, select

from app.api.deps import SessionDep
from app.research.auth import ResearcherId, SameOrigin
from app.research.material_parse import (
    MaterialExcerpt,
    MaterialFormat,
    MaterialKind,
    parse_material,
)
from app.research.material_records import find_material, owned_project
from app.research.material_storage import (
    MAX_UPLOAD,
    MaterialObject,
    MaterialStorageError,
)
from app.research.models import ResearchMaterial

router = APIRouter(
    tags=["research-materials"], prefix="/projects/{project_id}/materials"
)
FORMATS: dict[str, MaterialFormat] = {
    ".md": "markdown",
    ".markdown": "markdown",
    ".txt": "text",
    ".r": "r",
    ".pdf": "pdf",
    ".docx": "docx",
}


class MaterialView(BaseModel):
    id: UUID
    project_id: UUID
    filename: str
    format: str
    kind: str
    status: str
    limitation: str | None
    size: int
    excerpts: list[MaterialExcerpt]


def view_material(material: ResearchMaterial) -> MaterialView:
    return MaterialView.model_validate(material, from_attributes=True)


@router.get("")
def list_materials(
    project_id: UUID, session: SessionDep, researcher: ResearcherId
) -> list[MaterialView]:
    owned_project(session, researcher, project_id)
    return [
        view_material(material)
        for material in session.exec(
            select(ResearchMaterial)
            .where(ResearchMaterial.project_id == project_id)
            .order_by(col(ResearchMaterial.created_at).desc(), col(ResearchMaterial.id))
        )
    ]


@router.post("", status_code=201, dependencies=[SameOrigin])
def upload_material(
    project_id: UUID,
    session: SessionDep,
    researcher: ResearcherId,
    request_id: Annotated[UUID, Form()],
    kind: Annotated[MaterialKind, Form()],
    synthetic_only: Annotated[bool, Form()],
    file: UploadFile,
) -> MaterialView:
    owned_project(session, researcher, project_id)
    if not synthetic_only:
        raise HTTPException(422, "Declare permitted synthetic content before upload")
    filename = (file.filename or "").replace("\\", "/").split("/")[-1]
    if not filename or len(filename) > 240 or not filename.isprintable():
        raise HTTPException(422, "Invalid Material name")
    format = FORMATS.get(PurePath(filename).suffix.lower())
    if format is None:
        raise HTTPException(415, "Use PDF, DOCX, Markdown, plain text, or R")
    data = file.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "Upload limit is 10 MiB")

    checksum = sha256(data).hexdigest()
    parsed = parse_material(data, format, kind)
    if parsed.status == "rejected":
        raise HTTPException(422, parsed.limitation)

    owned_project(session, researcher, project_id, lock=True)
    existing = session.exec(
        select(ResearchMaterial).where(
            ResearchMaterial.project_id == project_id,
            ResearchMaterial.request_id == request_id,
        )
    ).first()
    if existing is not None:
        if (existing.filename, existing.kind, existing.checksum) != (
            filename,
            kind,
            checksum,
        ):
            raise HTTPException(409, "Request already used with a different Material")
        return view_material(existing)

    material = ResearchMaterial(
        project_id=project_id,
        request_id=request_id,
        filename=filename,
        format=format,
        kind=kind,
        checksum=checksum,
        size=len(data),
        status=parsed.status,
        limitation=parsed.limitation,
        excerpts=[
            cast(dict[str, JsonValue], item.model_dump()) for item in parsed.excerpts
        ],
    )
    try:
        MaterialObject(project_id, material.id).put(data)
    except MaterialStorageError:
        raise HTTPException(503, "Private Material storage is unavailable") from None
    session.add(material)
    session.commit()
    return view_material(material)


@router.get("/{material_id}/file", response_class=Response)
def download_material(
    project_id: UUID, material_id: UUID, session: SessionDep, researcher: ResearcherId
) -> Response:
    material = find_material(session, researcher, project_id, material_id)
    if material is None:
        raise HTTPException(404, "Material not found")
    try:
        data = MaterialObject(project_id, material.id).read()
    except MaterialStorageError:
        raise HTTPException(503, "Private Material storage is unavailable") from None
    if len(data) != material.size or sha256(data).hexdigest() != material.checksum:
        raise HTTPException(503, "Material failed integrity verification")
    return Response(
        data,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(material.filename)}",
            "X-Content-Type-Options": "nosniff",
        },
    )
