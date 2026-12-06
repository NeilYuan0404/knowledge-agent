from io import BytesIO
from zipfile import ZipFile

import pytest
from pypdf import PdfReader, PdfWriter

from app.research.material_document_worker import docx_sections, pdf_sections
from tests.api.routes.test_research_materials import synthetic_docx, synthetic_pdf


def test_pdf_preserves_page_locator_when_a_page_has_no_readable_text() -> None:
    result = pdf_sections(synthetic_pdf())
    assert result.status == "partial"
    assert result.limitation and "pages 2" in result.limitation
    assert [(item.locator, item.text.strip()) for item in result.excerpts] == [
        ("page:1", "Synthetic protocol.")
    ]


def test_pdf_reports_encryption_and_an_invalid_signature() -> None:
    reader = PdfReader(BytesIO(synthetic_pdf()))
    writer = PdfWriter()
    writer.append(reader)
    writer.encrypt("synthetic-password")
    output = BytesIO()
    writer.write(output)
    assert pdf_sections(output.getvalue()).limitation == "The PDF is encrypted."
    assert pdf_sections(b"not a PDF").limitation == "The PDF signature is invalid."


def test_word_retains_dictionary_table_and_marks_omitted_header() -> None:
    original = synthetic_docx()
    output = BytesIO()
    with ZipFile(output, "w") as document, ZipFile(BytesIO(original)) as original_zip:
        for name in original_zip.namelist():
            document.writestr(name, original_zip.read(name))
        document.writestr("word/header1.xml", b"synthetic omitted header")

    result = docx_sections(output.getvalue())
    assert result.status == "partial"
    assert result.limitation and "omitted" in result.limitation
    assert [(item.locator, item.text) for item in result.excerpts] == [
        ("table:1", "field | description\npatient_id | Synthetic identifier field")
    ]


def test_word_rejects_excess_package_members_and_entity_definitions() -> None:
    output = BytesIO()
    with ZipFile(output, "w") as document:
        for index in range(401):
            document.writestr(f"part{index}", b"")
    assert docx_sections(output.getvalue()).limitation == (
        "The Word package exceeds safe expansion limits."
    )

    output = BytesIO()
    with ZipFile(output, "w") as document:
        document.writestr(
            "[Content_Types].xml",
            b'<!DOCTYPE types [<!ENTITY text "synthetic">]><types>&text;</types>',
        )
    with pytest.raises(ValueError, match="Unsupported Word XML"):
        docx_sections(output.getvalue())


def test_word_reports_invalid_package_signature() -> None:
    assert docx_sections(b"not a Word document").limitation == (
        "The Word package signature is invalid."
    )
