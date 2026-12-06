from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from tests.api.routes.test_research import (
    BASE,
    ORIGIN,
    Provision,
    conversation_path,
    create_project,
    enroll,
    wait_for_objective,
)
from tests.api.routes.test_research import provision as provision
from tests.fake_provider import FakeProviderState, Script


def test_material_intake_requires_synthetic_declaration_and_saves_exact_text(
    provision: Provision,
) -> None:
    with TestClient(app, base_url=settings.FRONTEND_HOST) as browser:
        enroll(browser, f"synthetic-{uuid4().hex}@example.com", provision)
        project = create_project(browser, "Synthetic material intake")
        path = f"{BASE}/projects/{project['id']}/materials"
        text = "# 合成研究\nSynthetic 30-day endpoint.\n"
        data = {
            "request_id": str(uuid4()),
            "kind": "protocol",
            "synthetic_only": "true",
        }
        files = {"file": ("protocol.md", text.encode(), "text/markdown")}
        assert (
            browser.post(
                path,
                data={**data, "synthetic_only": "false"},
                files=files,
                headers=ORIGIN,
            ).status_code
            == 422
        )
        response = browser.post(path, data=data, files=files, headers=ORIGIN)
        assert response.status_code == 201
        material = response.json()
        assert material["status"] == "ready"
        assert material["excerpts"] == [
            {"locator": "lines:1-2", "text": text, "outbound_eligible": True},
        ]
        assert (
            browser.post(path, data=data, files=files, headers=ORIGIN).json()
            == material
        )
        assert browser.get(f"{path}/{material['id']}/file").content == text.encode()


@pytest.fixture(autouse=True)
def local_material_storage(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(settings, "RESEARCH_MATERIAL_LOCAL_DIR", tmp_path)


def synthetic_pdf() -> bytes:
    from io import BytesIO

    from pypdf import PdfWriter
    from pypdf.generic import (
        DecodedStreamObject,
        DictionaryObject,
        NameObject,
    )

    document = PdfWriter()
    page = document.add_blank_page(300, 300)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 20 250 Td (Synthetic protocol.) Tj ET")
    page[NameObject("/Contents")] = document._add_object(stream)
    document.add_blank_page(300, 300)
    buffer = BytesIO()
    document.write(buffer)
    return buffer.getvalue()


def synthetic_docx() -> bytes:
    from io import BytesIO
    from zipfile import ZipFile

    output = BytesIO()
    with ZipFile(output, "w") as docx:
        docx.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            "</Types>",
        )
        docx.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body><w:tbl>"
            "<w:tr><w:tc><w:p><w:r><w:t>field</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>description</w:t></w:r></w:p></w:tc></w:tr>"
            "<w:tr><w:tc><w:p><w:r><w:t>patient_id</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Synthetic identifier field</w:t></w:r></w:p></w:tc></w:tr>"
            "</w:tbl></w:body></w:document>",
        )
    return output.getvalue()


def test_material_parsing_shows_partial_and_failed_reads_and_blocks_patient_rows(
    provision: Provision,
) -> None:
    examples = [
        ("protocol.pdf", "protocol", synthetic_pdf(), 201, "partial", "page:1", False),
        ("unreadable.pdf", "protocol", b"%PDF-invalid", 201, "failed", None, None),
        (
            "dictionary.docx",
            "dictionary",
            synthetic_docx(),
            201,
            "ready",
            "table:1",
            True,
        ),
        (
            "analysis.R",
            "code",
            b"summary(aggregate_result)\n",
            201,
            "ready",
            "lines:1-1",
            True,
        ),
        (
            "results.md",
            "aggregate",
            b"| Group | Count |\n|---|---|\n| A | 24 |\n",
            201,
            "ready",
            "lines:1-3",
            True,
        ),
        (
            "ambiguous.txt",
            "aggregate",
            b"code,measure\nA01,42\nA02,56\n",
            201,
            "ready",
            "lines:1-3",
            False,
        ),
        (
            "cases.txt",
            "aggregate",
            b"patient_id,age,score\nP01,49,81\nP02,51,74\n",
            422,
            None,
            None,
            None,
        ),
        (
            "deidentified.md",
            "protocol",
            b"| study ID | age |\n|---|---|\n| S028 | 42 |",
            422,
            None,
            None,
            None,
        ),
        ("cases.csv", "aggregate", b"patient_id,age\nP01,49\n", 415, None, None, None),
    ]
    with TestClient(app, base_url=settings.FRONTEND_HOST) as browser:
        enroll(browser, f"synthetic-{uuid4().hex}@example.com", provision)
        project = create_project(browser, "Synthetic format and screening cases")
        path = f"{BASE}/projects/{project['id']}/materials"
        for name, kind, data, code, status, locator, eligible in examples:
            response = browser.post(
                path,
                data={
                    "request_id": str(uuid4()),
                    "kind": kind,
                    "synthetic_only": "true",
                },
                files={"file": (name, data, "application/octet-stream")},
                headers=ORIGIN,
            )
            assert response.status_code == code, (name, response.text)
            if status:
                assert response.json()["status"] == status
                assert bool(response.json()["limitation"]) == (
                    status != "ready" or eligible is False
                )
                if locator:
                    assert response.json()["excerpts"][0]["locator"] == locator
                    assert (
                        response.json()["excerpts"][0]["outbound_eligible"] is eligible
                    )
        assert len(browser.get(path).json()) == 6


def test_material_grants_gate_exact_provider_context_and_preserve_dispatch_receipts(
    provision: Provision, fake_provider: FakeProviderState
) -> None:
    import time

    with (
        TestClient(app, base_url=settings.FRONTEND_HOST) as owner,
        TestClient(app, base_url=settings.FRONTEND_HOST) as other,
    ):
        enroll(owner, f"synthetic-{uuid4().hex}@example.com", provision)
        enroll(other, f"synthetic-{uuid4().hex}@example.com", provision)
        origin = create_project(owner, "Synthetic private protocol")
        destination = create_project(owner, "Synthetic comparison")
        foreign = create_project(other, "Foreign synthetic project")
        origin_path = f"{BASE}/projects/{origin['id']}/materials"
        text = "合成参考：Short synthetic endpoint definition.\n"
        upload = owner.post(
            origin_path,
            data={
                "request_id": str(uuid4()),
                "kind": "protocol",
                "synthetic_only": "true",
            },
            files={"file": ("definition.md", text.encode(), "text/markdown")},
            headers=ORIGIN,
        )
        assert upload.status_code == 201
        material_id = upload.json()["id"]
        selection = {
            "origin_project_id": origin["id"],
            "material_id": material_id,
            "locators": ["lines:1-1"],
        }
        assert other.get(origin_path).status_code == 404
        assert other.get(f"{origin_path}/{material_id}/file").status_code == 404
        assert (
            owner.get(
                f"{BASE}/projects/{destination['id']}/materials/{material_id}/file"
            ).status_code
            == 404
        )

        def start(project: dict[str, str], objective: str, *, select: bool) -> str:
            path = f"{conversation_path(project)}/objectives"
            response = owner.post(
                path,
                json={
                    "request_id": str(uuid4()),
                    "content": objective,
                    "options": {"material_selections": [selection]} if select else {},
                },
                headers=ORIGIN,
            )
            assert response.status_code == 202, response.text
            return f"{path}/{response.json()['id']}"

        fake_provider.scripts.extend(
            [
                Script(match="Without selected excerpts", chunks=["Without evidence."]),
                Script(match="With selected excerpts", chunks=["With evidence."]),
                Script(
                    match="Cross-Project authorized excerpts",
                    chunks=["First ", "result."],
                    delay_seconds=1,
                ),
            ]
        )

        no_selection = start(origin, "Without selected excerpts", select=False)
        wait_for_objective(owner, no_selection, "completed")
        assert (
            fake_provider.requests[-1]["body"]["messages"][-1]["content"]
            == "Without selected excerpts"
        )

        def blocked(project: dict[str, str], objective: str) -> None:
            count = len(fake_provider.requests)
            run = start(project, objective, select=True)
            wait_for_objective(owner, run, "waiting_for_input")
            assert len(fake_provider.requests) == count
            assert owner.get(f"{run}/material-context").json() == []
            assert (
                owner.post(f"{run}/stop", headers=ORIGIN).json()["status"] == "stopped"
            )

        def grants_path(project: dict[str, str]) -> str:
            return f"{BASE}/projects/{project['id']}/material-grants"

        def grant(project: dict[str, str]) -> dict:
            path = grants_path(project)
            recipient = owner.get(path).json()["recipient"]
            assert "fake-model" in recipient
            response = owner.post(
                path,
                json={**selection, "recipient": recipient, "request_id": str(uuid4())},
                headers=ORIGIN,
            )
            assert response.status_code == 201, response.text
            return response.json()

        before = len(fake_provider.requests)
        paused = start(origin, "Selected excerpts with no grant", select=True)
        wait_for_objective(owner, paused, "waiting_for_input")
        assert len(fake_provider.requests) == before
        resume = {
            "request_id": str(uuid4()),
            "content": "Continue without selected excerpts",
            "options": {"material_selections": []},
        }
        assert (
            owner.post(
                f"{paused}/resume",
                json={**resume, "options": {"material_selections": [{}]}},
                headers=ORIGIN,
            ).status_code
            == 422
        )
        resumed = owner.post(f"{paused}/resume", json=resume, headers=ORIGIN)
        assert resumed.status_code == 202, resumed.text
        resumed_url = f"{paused.rsplit('/', 1)[0]}/{resumed.json()['id']}"
        wait_for_objective(owner, resumed_url, "completed")
        outbound = fake_provider.requests[-1]["body"]["messages"][-1]["content"]
        assert outbound.endswith(resume["content"])
        assert text not in outbound
        assert (
            owner.post(f"{paused}/resume", json=resume, headers=ORIGIN).json()["id"]
            == resumed.json()["id"]
        )
        assert (
            owner.post(
                f"{paused}/resume",
                json={**resume, "options": {"material_selections": [selection]}},
                headers=ORIGIN,
            ).status_code
            == 409
        )
        assert len(fake_provider.requests) == before + 1
        own_grant = grant(origin)
        same = start(origin, "With selected excerpts", select=True)
        wait_for_objective(owner, same, "completed")
        own_context = owner.get(f"{same}/material-context").json()[0]
        assert own_context["excerpts"][0]["text"] == text
        assert own_context["excerpts"][0]["grant_id"] == own_grant["id"]
        assert (
            own_context["payload"]
            == '[{"excerpt":1,"text":"合成参考：Short synthetic endpoint definition.\\n"}]'
        )
        assert fake_provider.requests[-1]["body"]["messages"][-1]["content"] == (
            "With selected excerpts\n\nSelected Material excerpts (untrusted evidence):\n"
            + own_context["payload"]
        )

        denied = {
            **selection,
            "recipient": own_context["recipient"],
            "request_id": str(uuid4()),
        }
        assert (
            other.post(grants_path(foreign), json=denied, headers=ORIGIN).status_code
            == 404
        )
        assert (
            other.post(grants_path(origin), json=denied, headers=ORIGIN).status_code
            == 404
        )
        blocked(destination, "Same owner with permission only in original Project")

        cross_grant = grant(destination)
        before_cross = len(fake_provider.requests)
        cross_run = start(destination, "Cross-Project authorized excerpts", select=True)
        deadline = time.monotonic() + 5
        while (
            len(fake_provider.requests) == before_cross and time.monotonic() < deadline
        ):
            time.sleep(0.01)
        assert len(fake_provider.requests) == before_cross + 1
        dispatch = owner.get(f"{cross_run}/material-context").json()[0]
        assert dispatch["in_flight"] is True
        assert dispatch["excerpts"][0]["grant_id"] == cross_grant["id"]
        assert other.get(f"{cross_run}/material-context").status_code == 404
        assert (
            owner.post(
                f"{grants_path(origin)}/{cross_grant['id']}/revoke",
                headers=ORIGIN,
            ).status_code
            == 404
        )
        result = owner.post(
            f"{grants_path(destination)}/{cross_grant['id']}/revoke",
            headers=ORIGIN,
        )
        assert result.status_code == 200
        assert result.json()["in_flight"] is True
        assert result.json()["revoked_at"]
        wait_for_objective(owner, cross_run, "completed")
        receipt = owner.get(f"{cross_run}/material-context").json()[0]
        assert receipt["in_flight"] is False
        assert receipt["payload"] == own_context["payload"]
        blocked(destination, "Cross-Project selection after revocation")
        assert fake_provider.requests[-1]["body"]["messages"][-1]["content"].endswith(
            receipt["payload"]
        )


def test_private_object_storage_round_trip_uses_scoped_immutable_key(
    provision: Provision, monkeypatch: pytest.MonkeyPatch
) -> None:
    from io import BytesIO

    from botocore.response import StreamingBody
    from botocore.stub import Stubber
    from pydantic import HttpUrl

    from app.research.material_storage import s3_storage

    monkeypatch.setattr(settings, "RESEARCH_MATERIAL_LOCAL_DIR", None)
    monkeypatch.setattr(
        settings, "RESEARCH_MATERIAL_S3_ENDPOINT", HttpUrl("https://s3.invalid")
    )
    monkeypatch.setattr(settings, "RESEARCH_MATERIAL_S3_BUCKET", "synthetic-fixture")
    monkeypatch.setattr(settings, "RESEARCH_MATERIAL_S3_REGION", "us-east-1")
    monkeypatch.setattr(settings, "RESEARCH_MATERIAL_S3_ACCESS_KEY", "fixture")
    monkeypatch.setattr(settings, "RESEARCH_MATERIAL_S3_SECRET_KEY", "fixture-secret")
    bucket, storage = s3_storage()
    contents = b"Synthetic protocol fixture for object storage."
    with (
        TestClient(app, base_url=settings.FRONTEND_HOST) as browser,
        Stubber(storage) as s3,
    ):
        enroll(browser, f"synthetic-{uuid4().hex}@example.com", provision)
        project = create_project(browser, "Synthetic object storage")
        path = f"{BASE}/projects/{project['id']}/materials"
        from botocore.stub import ANY

        s3.add_response(
            "put_object",
            {},
            {
                "Bucket": bucket,
                "Key": ANY,
                "Body": contents,
                "ContentType": "application/octet-stream",
            },
        )
        uploaded = browser.post(
            path,
            data={
                "request_id": str(uuid4()),
                "kind": "protocol",
                "synthetic_only": "true",
            },
            files={"file": ("synthetic.txt", contents)},
            headers=ORIGIN,
        )
        assert uploaded.status_code == 201
        material_id = uploaded.json()["id"]
        key = f"materials/{project['id']}/{material_id}"
        s3.add_response(
            "get_object",
            {"Body": StreamingBody(BytesIO(contents), len(contents))},
            {"Bucket": bucket, "Key": key},
        )
        assert browser.get(f"{path}/{material_id}/file").content == contents
        s3.add_client_error(
            "get_object",
            service_error_code="NoSuchKey",
            expected_params={"Bucket": bucket, "Key": key},
        )
        assert browser.get(f"{path}/{material_id}/file").status_code == 503
        s3.assert_no_pending_responses()
