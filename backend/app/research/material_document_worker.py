"""Constrained PDF and DOCX extraction. Invoked in a separate process."""

import io
import re
import resource
import sys
from xml.etree import ElementTree
from zipfile import ZipFile

from pypdf import PdfReader, filters
from pypdf.errors import PyPdfError

from app.research.material_parse import (
    MAX_EXTRACTED_BYTES,
    MaterialExcerpt,
    ParseResult,
    excerpt,
)

MAX_PAGES = 100
MAX_ZIP_MEMBERS = 400
MAX_ZIP_EXPANDED = 32 * 1024 * 1024
MAX_XML = 6 * 1024 * 1024
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
CONTENT_TYPES = "{http://schemas.openxmlformats.org/package/2006/content-types}"


def limited_sections(
    sections: list[MaterialExcerpt], limitation: str | None = None
) -> ParseResult:
    kept = []
    total = 0
    for section in sections:
        total += len(section.text.encode())
        if total > MAX_EXTRACTED_BYTES:
            limitation = "The extraction limit was reached."
            break
        kept.append(section)
    if not kept:
        return ParseResult(
            status="failed", limitation=limitation or "No readable text was found."
        )
    return ParseResult(
        status="partial" if limitation else "ready",
        limitation=limitation,
        excerpts=kept,
    )


def pdf_sections(contents: bytes) -> ParseResult:
    if not contents.startswith(b"%PDF-"):
        return ParseResult(status="failed", limitation="The PDF signature is invalid.")
    for name in (
        "JBIG2_MAX_OUTPUT_LENGTH",
        "LZW_MAX_OUTPUT_LENGTH",
        "RUN_LENGTH_MAX_OUTPUT_LENGTH",
        "ZLIB_MAX_OUTPUT_LENGTH",
        "MAX_DECLARED_STREAM_LENGTH",
        "MAX_ARRAY_BASED_STREAM_OUTPUT_LENGTH",
        "FLATE_MAX_BUFFER_SIZE",  # typos:ignore
    ):
        setattr(filters, name, 8 * 1024 * 1024)
    filters.JBIG2DEC_BINARY = None
    document = PdfReader(io.BytesIO(contents), strict=True)
    if document.is_encrypted:
        return ParseResult(status="failed", limitation="The PDF is encrypted.")
    limit = min(len(document.pages), MAX_PAGES)
    omissions = []
    sections = []
    total = 0
    limitation = (
        f"Only pages 1–{limit} were inspected." if len(document.pages) > limit else ""
    )
    if document.root_object.get("/Names") or document.root_object.get("/AcroForm"):
        limitation += " Attached files and interactive fields were omitted."
    for number in range(1, limit + 1):
        page = document.pages[number - 1]
        try:
            text = page.extract_text(extraction_mode="layout")
            resources = page.get("/Resources")
            objects = resources.get_object().get("/XObject") if resources else None
            if page.get("/Annots") or objects or not text.strip():
                omissions.append(str(number))
        except PyPdfError, ValueError, KeyError, TypeError:
            omissions.append(str(number))
            continue
        if text.strip():
            total += len(text.encode())
            if total > MAX_EXTRACTED_BYTES:
                limitation += f" The extraction limit was reached on page {number}."
                break
            sections.append(excerpt(f"page:{number}", text))
    if omissions:
        limitation += (
            " Unreadable or omitted content on pages " + ", ".join(omissions) + "."
        )
    return limited_sections(sections, limitation.strip() or None)


def package_xml(package: ZipFile, name: str) -> ElementTree.Element:
    info = package.getinfo(name)
    if info.file_size > MAX_XML:
        raise ValueError("Word XML is too large")
    with package.open(info) as source:
        xml = source.read(MAX_XML + 1)
    if (
        len(xml) > MAX_XML
        or b"\0" in xml
        or re.search(rb"<!\s*(?:DOCTYPE|ENTITY)", xml, re.I)
    ):
        raise ValueError("Unsupported Word XML")
    return ElementTree.fromstring(xml)


def paragraph_text(paragraph: ElementTree.Element) -> str:
    breaks = {f"{WORD}tab": "\t", f"{WORD}br": "\n", f"{WORD}cr": "\n"}
    return "".join(
        (node.text or "") if node.tag == f"{WORD}t" else breaks.get(node.tag, "")
        for node in paragraph.iter()
    )


def table_text(table: ElementTree.Element) -> str:
    return "\n".join(
        " | ".join(
            " ".join(paragraph_text(part) for part in cell.findall(f"{WORD}p")).replace(
                "\n", " "
            )
            for cell in row.findall(f"{WORD}tc")
        )
        for row in table.findall(f"{WORD}tr")
    )


def docx_sections(contents: bytes) -> ParseResult:
    if not contents.startswith(b"PK\x03\x04"):
        return ParseResult(
            status="failed", limitation="The Word package signature is invalid."
        )
    with ZipFile(io.BytesIO(contents)) as package:
        members = package.infolist()
        names = {item.filename for item in members}
        if (
            len(members) > MAX_ZIP_MEMBERS
            or len(names) != len(members)
            or sum(item.file_size for item in members) > MAX_ZIP_EXPANDED
        ):
            return ParseResult(
                status="failed",
                limitation="The Word package exceeds safe expansion limits.",
            )
        types = package_xml(package, "[Content_Types].xml")
        if types.tag != f"{CONTENT_TYPES}Types" or not any(
            node.attrib.get("PartName") == "/word/document.xml"
            and node.attrib.get("ContentType")
            == "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
            for node in types.findall(f"{CONTENT_TYPES}Override")
        ):
            return ParseResult(
                status="failed", limitation="The package is not a DOCX document."
            )
        document = package_xml(package, "word/document.xml")

    body = document.find(f"{WORD}body") if document.tag == f"{WORD}document" else None
    if body is None:
        return ParseResult(
            status="failed", limitation="The main Word document is missing."
        )
    omitted = any(
        name.startswith(
            (
                "word/header",
                "word/footer",
                "word/footnotes",
                "word/endnotes",
                "word/comments",
                "word/media/",
                "word/embeddings/",
            )
        )
        for name in names
    )
    hidden = {
        "drawing",
        "pict",
        "object",
        "altChunk",
        "txbxContent",
        "del",
        "ins",
        "vanish",
        "fldSimple",
        "fldChar",
        "sdt",
        "instrText",
    }
    omitted |= any(
        node.tag in {f"{WORD}{tag}" for tag in hidden} for node in body.iter()
    )
    sections = []
    paragraphs = tables = 0
    for child in body:
        if child.tag == f"{WORD}p":
            paragraphs += 1
            text, locator = paragraph_text(child), f"paragraph:{paragraphs}"
        elif child.tag == f"{WORD}tbl":
            tables += 1
            text, locator = table_text(child), f"table:{tables}"
            omitted |= child.find(f".//{WORD}tbl") is not None
        else:
            omitted |= child.tag != f"{WORD}sectPr"
            continue
        if text.strip():
            sections.append(excerpt(locator, text))
    return limited_sections(
        sections,
        "Some Word content outside supported paragraphs and tables was omitted."
        if omitted
        else None,
    )


def main() -> None:
    resource.setrlimit(resource.RLIMIT_AS, (224 * 1024 * 1024, 224 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_CPU, (6, 7))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    try:
        contents = sys.stdin.buffer.read(10 * 1024 * 1024 + 1)
        parser = pdf_sections if sys.argv[1] == "pdf" else docx_sections
        result = parser(contents)
    except Exception:
        # Parsing errors may quote private input. Return a fixed status instead.
        result = ParseResult(
            status="failed", limitation="The document could not be read."
        )
    sys.stdout.write(result.model_dump_json())


if __name__ == "__main__":
    main()
