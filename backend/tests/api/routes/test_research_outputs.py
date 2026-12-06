from uuid import uuid4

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
