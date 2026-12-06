import time
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import text
from sqlmodel import Session, select

from app.core.config import settings
from app.core.db import engine
from app.main import app
from app.research.models import ResearchProject
from tests.api.routes.test_research import (
    BASE,
    ORIGIN,
    Provision,
    conversation_path,
    create_project,
    enroll,
    sign_in,
)
from tests.api.routes.test_research import (
    provision as provision,
)


def test_researcher_reviews_project_memory_with_original_messages(
    provision: Provision,
) -> None:
    with TestClient(app, base_url=settings.FRONTEND_HOST) as browser:
        enroll(browser, f"memory-{uuid4().hex}@example.com", provision)
        project = create_project(browser, "Synthetic follow-up")
        conversation = conversation_path(project)
        original = browser.get(conversation).json()["messages"][0]
        discussion = browser.post(
            f"{conversation}/messages",
            json={
                "request_id": str(uuid4()),
                "content": "The team suggests an eight-week follow-up.",
            },
            headers=ORIGIN,
        ).json()
        path = f"{BASE}/projects/{project['id']}/memory"
        memory = browser.get(path)
        assert memory.status_code == 200
        assert memory.json()["confirmed"] == []
        assert memory.json()["proposed"] == []

        def record(kind: str, statement: str, message_id: int) -> dict:
            body = {
                "request_id": str(uuid4()),
                "kind": kind,
                "statement": statement,
                "message": {
                    "conversation_id": project["conversation_id"],
                    "message_id": message_id,
                },
            }
            response = browser.post(f"{path}/proposals", json=body, headers=ORIGIN)
            assert response.status_code == 201, response.text
            return response.json()

        decision = record("decision", "Review outcomes at week eight", discussion["id"])
        question = record("open_question", "When is the index visit?", original["id"])
        memory = browser.get(path).json()
        assert memory["confirmed"] == []
        assert memory["proposed"] == [decision]
        assert memory["open_questions"] == [question]
        assert decision["message"] == {
            "conversation_id": project["conversation_id"],
            "message_id": discussion["id"],
            "author": "researcher",
            "content": "The team suggests an eight-week follow-up.",
        }

        mixed = browser.post(
            f"{path}/confirmations",
            json={
                "request_id": str(uuid4()),
                "expected_version": memory["version"],
                "proposal_ids": [decision["id"], question["id"]],
            },
            headers=ORIGIN,
        )
        assert mixed.status_code == 409
        assert browser.get(path).json() == memory

        receipt = browser.post(
            f"{path}/confirmations",
            json={
                "request_id": str(uuid4()),
                "expected_version": memory["version"],
                "proposal_ids": [decision["id"]],
            },
            headers=ORIGIN,
        )
        assert receipt.status_code == 201, receipt.text
        updated = browser.get(path).json()
        assert updated["proposed"] == []
        assert updated["open_questions"] == [question]
        assert len(updated["confirmed"]) == 1
        assert updated["confirmed"][0]["statement"] == "Review outcomes at week eight"
        assert updated["confirmed"][0]["confirmation"]["id"] == receipt.json()["id"]
        assert updated["confirmed"][0]["message"] == decision["message"]


def test_related_proposals_are_reviewed_atomically_and_once(
    provision: Provision,
) -> None:
    with TestClient(app, base_url=settings.FRONTEND_HOST) as browser:
        enroll(browser, f"memory-{uuid4().hex}@example.com", provision)
        project = create_project(browser, "Synthetic protocol review")
        other = create_project(browser, "Unrelated protocol")
        original_path = conversation_path(project)
        original = browser.get(original_path).json()["messages"][0]
        foreign_message = browser.get(conversation_path(other)).json()["messages"][0]
        path = f"{BASE}/projects/{project['id']}/memory"
        draft = {
            "request_id": str(uuid4()),
            "kind": "key_parameter",
            "statement": "Use a follow-up length of eight weeks",
            "message": {
                "conversation_id": project["conversation_id"],
                "message_id": original["id"],
            },
        }
        foreign = {
            **draft,
            "message": {
                "conversation_id": other["conversation_id"],
                "message_id": foreign_message["id"],
            },
        }
        assert (
            browser.post(f"{path}/proposals", json=foreign, headers=ORIGIN).status_code
            == 404
        )
        unknown_source = {
            **draft,
            "sources": [{"kind": "literature", "source_id": str(uuid4())}],
        }
        assert (
            browser.post(
                f"{path}/proposals", json=unknown_source, headers=ORIGIN
            ).status_code
            == 404
        )
        key_parameter = browser.post(f"{path}/proposals", json=draft, headers=ORIGIN)
        assert key_parameter.status_code == 201
        assert (
            browser.post(f"{path}/proposals", json=draft, headers=ORIGIN).json()
            == key_parameter.json()
        )
        stale = browser.get(path).json()["version"]
        change = browser.post(
            f"{path}/proposals",
            headers=ORIGIN,
            json={
                **draft,
                "request_id": str(uuid4()),
                "kind": "protocol_change",
                "statement": "Schedule a synthetic week-eight review visit",
            },
        )
        assert change.status_code == 201
        selected = [key_parameter.json()["id"], change.json()["id"]]
        attempt = {
            "request_id": str(uuid4()),
            "expected_version": stale,
            "proposal_ids": selected,
        }
        assert (
            browser.post(
                f"{path}/confirmations", json=attempt, headers=ORIGIN
            ).status_code
            == 409
        )
        memory = browser.get(path).json()
        assert memory["confirmed"] == []
        attempt["expected_version"] = memory["version"]
        missing = {**attempt, "proposal_ids": [selected[0], str(uuid4())]}
        assert (
            browser.post(
                f"{path}/confirmations", json=missing, headers=ORIGIN
            ).status_code
            == 404
        )
        assert browser.get(path).json() == memory
        assert (
            browser.post(
                f"{path}/confirmations",
                json=attempt,
                headers={"Origin": "https://other.example"},
            ).status_code
            == 403
        )

        receipt = browser.post(f"{path}/confirmations", json=attempt, headers=ORIGIN)
        assert receipt.status_code == 201
        assert receipt.json()["researcher_id"] == browser.get(f"{BASE}/session").json()
        reordered = {**attempt, "proposal_ids": selected[::-1]}
        assert (
            browser.post(f"{path}/confirmations", json=reordered, headers=ORIGIN).json()
            == receipt.json()
        )
        altered = {**attempt, "proposal_ids": selected[:1]}
        assert (
            browser.post(
                f"{path}/confirmations", json=altered, headers=ORIGIN
            ).status_code
            == 409
        )
        confirmed = browser.get(path).json()
        assert confirmed["proposed"] == []
        assert [p["id"] for p in confirmed["confirmed"]] == selected
        repeated = {
            **attempt,
            "request_id": str(uuid4()),
            "expected_version": confirmed["version"],
        }
        assert (
            browser.post(
                f"{path}/confirmations", json=repeated, headers=ORIGIN
            ).status_code
            == 409
        )
        assert browser.get(path).json() == confirmed


def test_two_reviewer_tabs_cannot_confirm_the_same_decision_twice(
    provision: Provision,
) -> None:
    email = f"memory-{uuid4().hex}@example.com"
    with (
        TestClient(app, base_url=settings.FRONTEND_HOST) as first,
        TestClient(app, base_url=settings.FRONTEND_HOST) as second,
        TestClient(app, base_url=settings.FRONTEND_HOST) as foreign,
    ):
        enroll(first, email, provision)
        sign_in(second, email)
        enroll(foreign, f"memory-{uuid4().hex}@example.com", provision)
        project = create_project(first, "Synthetic concurrent review")
        original = first.get(conversation_path(project)).json()["messages"][0]
        path = f"{BASE}/projects/{project['id']}/memory"
        response = first.post(
            f"{path}/proposals",
            headers=ORIGIN,
            json={
                "request_id": str(uuid4()),
                "kind": "decision",
                "statement": "Review the synthetic dataset first",
                "message": {
                    "conversation_id": project["conversation_id"],
                    "message_id": original["id"],
                },
            },
        )
        assert response.status_code == 201
        proposal_id = response.json()["id"]
        memory = first.get(path).json()
        assert second.get(path).json() == memory
        payload = {
            "expected_version": memory["version"],
            "proposal_ids": [proposal_id],
        }
        assert foreign.get(path).status_code == 404
        assert (
            foreign.post(
                f"{path}/confirmations",
                headers=ORIGIN,
                json={**payload, "request_id": str(uuid4())},
            ).status_code
            == 404
        )

        def submit(tab: TestClient) -> Response:
            return tab.post(
                f"{path}/confirmations",
                headers=ORIGIN,
                json={**payload, "request_id": str(uuid4())},
            )

        with ThreadPoolExecutor(max_workers=2) as tabs:
            with Session(engine) as blocker, engine.connect() as monitor:
                blocker.exec(
                    select(ResearchProject)
                    .where(ResearchProject.id == UUID(project["id"]))
                    .with_for_update()
                ).one()
                pending = [tabs.submit(submit, tab) for tab in (first, second)]
                deadline = time.monotonic() + 5
                # Release the row only after both real confirmation requests are blocked.
                while time.monotonic() < deadline:
                    blocked = monitor.execute(
                        text(
                            "SELECT count(*) FROM pg_stat_activity "
                            "WHERE datname = current_database() "
                            "AND wait_event_type = 'Lock' "
                            "AND query LIKE 'SELECT researchproject.%FOR UPDATE'"
                        )
                    ).scalar_one()
                    if blocked == 2:
                        break
                    monitor.rollback()
                    time.sleep(0.02)
                else:
                    raise AssertionError(
                        "Both reviewers did not contend for the Project row"
                    )
            attempts = [attempt.result(timeout=5) for attempt in pending]

        assert sorted(response.status_code for response in attempts) == [201, 409]
        saved = second.get(path).json()
        assert saved["version"] == memory["version"] + 1
        assert [record["id"] for record in saved["confirmed"]] == [proposal_id]
        assert saved["proposed"] == []
