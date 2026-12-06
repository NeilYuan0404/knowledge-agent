"""Bounded extraction for synthetic research Materials."""

import re
import subprocess
import sys
from typing import Literal

from pydantic import BaseModel, ValidationError

from app.research.material_screen import screen_material_text

MaterialKind = Literal["protocol", "literature", "code", "dictionary", "aggregate"]
MaterialFormat = Literal["pdf", "docx", "markdown", "text", "r"]

MAX_EXTRACTED_BYTES = 48_000


class MaterialExcerpt(BaseModel):
    locator: str
    text: str
    outbound_eligible: bool = False


class ParseResult(BaseModel):
    status: Literal["ready", "partial", "failed", "rejected"]
    limitation: str | None = None
    excerpts: list[MaterialExcerpt] = []


def excerpt(locator: str, text: str) -> MaterialExcerpt:
    return MaterialExcerpt(locator=locator, text=text)


def text_sections(contents: bytes) -> ParseResult:
    try:
        text = contents.decode("utf-8-sig")
    except UnicodeDecodeError:
        return ParseResult(status="failed", limitation="The file is not valid UTF-8.")
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", text):
        return ParseResult(
            status="failed", limitation="The text contains binary controls."
        )
    if not text.strip():
        return ParseResult(status="failed", limitation="No readable text was found.")

    lines = text.splitlines(keepends=True)
    excerpts = []
    start = 0
    total = 0
    while start < len(lines):
        end = start
        size = 0
        # Whole original lines can be reviewed individually and retain their endings.
        while end < len(lines):
            next_size = len(lines[end].encode())
            if size and size + next_size > 600:
                break
            if total + size + next_size > MAX_EXTRACTED_BYTES:
                break
            size += next_size
            end += 1
        if end == start:
            break
        excerpts.append(excerpt(f"lines:{start + 1}-{end}", "".join(lines[start:end])))
        total += size
        start = end
    return ParseResult(
        status="ready" if start == len(lines) else "partial",
        limitation=None if start == len(lines) else "The extraction limit was reached.",
        excerpts=excerpts,
    )


def document_sections(contents: bytes, format: MaterialFormat) -> ParseResult:
    try:
        child = subprocess.run(
            [sys.executable, "-m", "app.research.material_document_worker", format],
            input=contents,
            capture_output=True,
            check=True,
            timeout=8,
            env={"PATH": ""},
        )
        return ParseResult.model_validate_json(child.stdout)
    except subprocess.TimeoutExpired:
        return ParseResult(status="failed", limitation="The document read timed out.")
    except OSError, subprocess.CalledProcessError, ValidationError:
        return ParseResult(
            status="failed", limitation="The document could not be read safely."
        )


def parse_material(
    contents: bytes, format: MaterialFormat, kind: MaterialKind
) -> ParseResult:
    document = format in ("pdf", "docx")
    result = (
        document_sections(contents, format) if document else text_sections(contents)
    )
    if result.status == "failed":
        return result
    text = (
        "\n".join(item.text for item in result.excerpts)
        if document
        else contents.decode("utf-8-sig")
    )
    screening = screen_material_text(text, kind)
    if screening == "patient_rows":
        return ParseResult(
            status="rejected",
            limitation="Patient-level rows, including de-identified rows, are outside this rehearsal.",
        )
    if result.status == "ready" and screening == "ambiguous":
        result.limitation = "The content could not be classified for external AI use."
    if result.status == "ready" and screening == "eligible":
        for section in result.excerpts:
            section.outbound_eligible = (
                screen_material_text(section.text, kind) == "eligible"
            )
    return result
