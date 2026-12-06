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


def test_output_save_preserves_concurrent_draft_and_retries(
    provision: Provision,
) -> None:
    with TestClient(app, base_url=settings.FRONTEND_HOST) as browser:
        enroll(browser, f"output-{uuid4().hex}@example.com", provision)
        project = create_project(browser, "Synthetic study")
        outputs = f"{BASE}/projects/{project['id']}/outputs"
        created = browser.post(
            outputs,
            json={
                "kind": "protocol",
                "language": "English",
                "request_id": str(uuid4()),
            },
            headers=ORIGIN,
        )
        assert created.status_code == 201, created.text
        output = created.json()
        path = f"{outputs}/{output['id']}"
        first = {
            "request_id": str(uuid4()),
            "expected_revision": output["current"]["id"],
        }
        saved = browser.post(
            f"{path}/edits",
            json={**first, "content": "# Researcher edit"},
            headers=ORIGIN,
        )
        assert saved.status_code == 201, saved.text
        assert (
            browser.post(
                f"{path}/edits",
                json={**first, "content": "# Researcher edit"},
                headers=ORIGIN,
            ).json()
            == saved.json()
        )
        competing = browser.post(
            f"{path}/edits",
            json={**first, "request_id": str(uuid4()), "content": "Competing draft"},
            headers=ORIGIN,
        )
        assert competing.status_code == 409, competing.text
        assert competing.json()["detail"]["current"]["content"] == "# Researcher edit"
        assert browser.get(path).json()["current"]["id"] == saved.json()["id"]


def test_generated_r_is_a_proposal_and_review_tracks_exact_revision(
    provision: Provision, fake_provider: FakeProviderState
) -> None:
    code = "# Compute the aggregate locally\nsummary(values)"
    fake_provider.scripts.append(Script(match="Draft synthetic code", chunks=[code]))
    with TestClient(app, base_url=settings.FRONTEND_HOST) as browser:
        enroll(browser, f"output-{uuid4().hex}@example.com", provision)
        project = create_project(browser, "Synthetic study")
        outputs = f"{BASE}/projects/{project['id']}/outputs"
        created = browser.post(
            outputs,
            json={
                "kind": "r_script",
                "language": "English",
                "request_id": str(uuid4()),
            },
            headers=ORIGIN,
        ).json()
        path = f"{outputs}/{created['id']}"
        base = created["current"]["id"]
        objectives = f"{conversation_path(project)}/objectives"
        started = browser.post(
            objectives,
            json={
                "request_id": str(uuid4()),
                "kind": "draft_output",
                "content": "Draft synthetic code",
                "options": {"output_id": created["id"], "expected_revision": base},
            },
            headers=ORIGIN,
        )
        assert started.status_code == 202, started.text
        wait_for_objective(browser, f"{objectives}/{started.json()['id']}", "completed")
        draft = browser.get(path).json()
        assert draft["current"]["id"] == base
        assert draft["accepted_revision_id"] is None
        proposal = draft["revisions"][0]
        assert proposal["kind"] == "proposal"
        assert proposal["content"] == code
        assert proposal["base_id"] == base
        assert draft["language"] == "English"
        applied = browser.post(
            f"{path}/applications",
            json={
                "expected_revision": base,
                "revision_id": proposal["id"],
                "request_id": str(uuid4()),
            },
            headers=ORIGIN,
        ).json()
        review = {
            "expected_revision": applied["id"],
            "revision_id": applied["id"],
            "request_id": str(uuid4()),
        }
        assert (
            browser.post(f"{path}/reviews", json=review, headers=ORIGIN).status_code
            == 422
        )
        receipt = browser.post(
            f"{path}/reviews", json={**review, "reviewed": True}, headers=ORIGIN
        )
        assert receipt.status_code == 200, receipt.text
        assert receipt.json()["reviewed_by"] == browser.get(f"{BASE}/session").json()
        restored = browser.post(
            f"{path}/restorations",
            json={
                "expected_revision": applied["id"],
                "revision_id": base,
                "request_id": str(uuid4()),
            },
            headers=ORIGIN,
        ).json()
        assert restored["kind"] == "restored"
        assert restored["content"] == ""
        assert restored["id"] != base
        assert (
            browser.post(
                f"{path}/reviews",
                json={**review, "reviewed": True, "request_id": str(uuid4())},
                headers=ORIGIN,
            ).status_code
            == 409
        )
        draft = browser.get(path).json()
        assert draft["current"]["id"] == restored["id"]
        assert draft["accepted_revision_id"] == applied["id"]


def test_output_cites_dispatched_aggregates_and_leaves_competing_edit_intact(
    provision: Provision,
    fake_provider: FakeProviderState,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(settings, "RESEARCH_MATERIAL_LOCAL_DIR", tmp_path)
    prompt = "Summarize the supplied synthetic count"
    content = "第 30 天的匿名记录共有 12 条。[M1] 其他结果尚未提供。[M99]"
    fake_provider.scripts.append(
        Script(match=prompt, chunks=[content], delay_seconds=0.6)
    )
    with TestClient(app, base_url=settings.FRONTEND_HOST) as browser:
        enroll(browser, f"output-{uuid4().hex}@example.com", provision)
        project = create_project(browser, "Synthetic aggregate review")
        other = create_project(browser, "Separate project")
        project_url = f"{BASE}/projects/{project['id']}"
        outputs = f"{project_url}/outputs"
        created = browser.post(
            outputs,
            json={"kind": "analysis_plan", "request_id": str(uuid4())},
            headers=ORIGIN,
        ).json()
        path = f"{outputs}/{created['id']}"
        assert (
            browser.get(
                f"{BASE}/projects/{other['id']}/outputs/{created['id']}"
            ).status_code
            == 404
        )
        base = created["current"]["id"]
        aggregate = "Follow-up at day 30.\n合成汇总：共有 12 条匿名记录。\n"
        material = browser.post(
            f"{project_url}/materials",
            files={"file": ("aggregate.md", aggregate.encode(), "text/markdown")},
            data={
                "request_id": str(uuid4()),
                "kind": "aggregate",
                "synthetic_only": "true",
            },
            headers=ORIGIN,
        )
        assert material.status_code == 201, material.text
        selection = {
            "origin_project_id": project["id"],
            "material_id": material.json()["id"],
            "locators": ["lines:1-2"],
        }
        grants = f"{project_url}/material-grants"
        grant = browser.post(
            grants,
            json={
                **selection,
                "request_id": str(uuid4()),
                "recipient": browser.get(grants).json()["recipient"],
            },
            headers=ORIGIN,
        )
        assert grant.status_code == 201, grant.text
        objectives = f"{conversation_path(project)}/objectives"
        started = browser.post(
            objectives,
            json={
                "request_id": str(uuid4()),
                "kind": "draft_output",
                "content": prompt,
                "options": {
                    "output_id": created["id"],
                    "expected_revision": base,
                    "material_selections": [selection],
                },
            },
            headers=ORIGIN,
        )
        assert started.status_code == 202, started.text
        status = f"{objectives}/{started.json()['id']}"
        wait_for_objective(browser, status, "running")
        edit = browser.post(
            f"{path}/edits",
            json={
                "request_id": str(uuid4()),
                "expected_revision": base,
                "content": "独立的研究者修改",
            },
            headers=ORIGIN,
        )
        assert edit.status_code == 201, edit.text
        wait_for_objective(browser, status, "completed")
        view = browser.get(path).json()
        assert view["current"]["content"] == "独立的研究者修改"
        proposal = next(
            item for item in view["revisions"] if item["kind"] == "proposal"
        )
        assert proposal["content"] == content
        assert proposal["citations"][0]["excerpt"] == aggregate
        assert proposal["citations"][0]["source_id"] == selection["material_id"]
        assert proposal["unresolved_citations"] == ["M99"]
        assert (
            browser.post(
                f"{path}/applications",
                json={
                    "request_id": str(uuid4()),
                    "expected_revision": edit.json()["id"],
                    "revision_id": proposal["id"],
                },
                headers=ORIGIN,
            ).status_code
            == 409
        )

        # A stale outbound approval cannot be reused by confirming the pause.
        before = len(fake_provider.requests)
        request = {
            "request_id": str(uuid4()),
            "kind": "draft_output",
            "content": "Restart a synthetic draft from the current version",
            "options": {
                "output_id": created["id"],
                "expected_revision": base,
                "include_current_text": True,
            },
        }
        stale = browser.post(objectives, json=request, headers=ORIGIN)
        assert stale.status_code == 202, stale.text
        stale_url = f"{objectives}/{stale.json()['id']}"
        assert wait_for_objective(browser, stale_url, "waiting_for_input")[
            "failure"
        ] == ("consequential_choice")
        assert (
            browser.post(
                f"{stale_url}/resume",
                json={"request_id": str(uuid4()), "content": "Continue"},
                headers=ORIGIN,
            ).status_code
            == 409
        )
        assert len(fake_provider.requests) == before
        assert browser.post(f"{stale_url}/stop", headers=ORIGIN).json()["status"] == (
            "stopped"
        )

        restarted = browser.post(
            objectives,
            json={
                **request,
                "request_id": str(uuid4()),
                "options": {
                    "output_id": created["id"],
                    "expected_revision": edit.json()["id"],
                    "include_current_text": False,
                },
            },
            headers=ORIGIN,
        )
        assert restarted.status_code == 202, restarted.text
        wait_for_objective(
            browser, f"{objectives}/{restarted.json()['id']}", "completed"
        )
        assert len(fake_provider.requests) == before + 1
        outbound = fake_provider.requests[-1]["body"]["messages"][-1]["content"]
        assert outbound == request["content"]


def test_empty_formatted_output_draft_records_reported_model_usage(
    provision: Provision, fake_provider: FakeProviderState
) -> None:
    prompt = "Draft a synthetic fixture with no content"
    fake_provider.scripts.append(Script(match=prompt, chunks=["```r\n\n```"]))
    with TestClient(app, base_url=settings.FRONTEND_HOST) as browser:
        enroll(browser, f"output-{uuid4().hex}@example.com", provision)
        project = create_project(browser, "Synthetic empty draft")
        output = browser.post(
            f"{BASE}/projects/{project['id']}/outputs",
            json={"kind": "r_script", "request_id": str(uuid4())},
            headers=ORIGIN,
        ).json()
        objectives = f"{conversation_path(project)}/objectives"
        started = browser.post(
            objectives,
            json={
                "request_id": str(uuid4()),
                "kind": "draft_output",
                "content": prompt,
                "options": {
                    "output_id": output["id"],
                    "expected_revision": output["current"]["id"],
                },
            },
            headers=ORIGIN,
        )
        assert started.status_code == 202, started.text
        failed = wait_for_objective(
            browser, f"{objectives}/{started.json()['id']}", "failed"
        )
        assert failed["failure"] == "provider_failure"
        assert failed["usage"]["remaining_tokens"] == 59985
