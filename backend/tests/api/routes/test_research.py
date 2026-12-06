import os
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from datetime import timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, col, delete

from app.core.config import settings
from app.core.db import engine
from app.main import app
from app.models import User
from app.research import operator_cli
from app.research.models import ResearchObjective
from tests.fake_provider import FakeProviderState, Script

BASE = f"{settings.API_V1_STR}/research"
ORIGIN = {"Origin": settings.FRONTEND_HOST}
PASSWORD = "synthetic-researcher-password"


Provision = Callable[[str, str], str]


@pytest.fixture
def provision(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Iterator[Provision]:
    researchers: set[str] = set()

    def run(action: str, email: str) -> str:
        researchers.add(email)
        with monkeypatch.context() as cli:
            cli.setattr(sys, "argv", ["app.research.operator_cli", action, email])
            operator_cli.main()
        return capsys.readouterr().out.strip()

    yield run
    with Session(engine) as session:
        session.exec(delete(User).where(col(User.email).in_(researchers)))
        session.commit()


def enroll(browser: TestClient, email: str, provision: Provision) -> None:
    token = provision("invite", email)
    assert (
        browser.post(
            f"{BASE}/login", json={"email": email, "password": PASSWORD}, headers=ORIGIN
        ).status_code
        == 401
    )
    claim = {"token": token, "password": PASSWORD}
    assert browser.post(f"{BASE}/enroll", json=claim, headers=ORIGIN).status_code == 204
    assert browser.post(f"{BASE}/enroll", json=claim, headers=ORIGIN).status_code == 400
    sign_in(browser, email)


def sign_in(browser: TestClient, email: str) -> None:
    response = browser.post(
        f"{BASE}/login", json={"email": email, "password": PASSWORD}, headers=ORIGIN
    )
    assert response.status_code == 204


def create_project(browser: TestClient, title: str) -> dict[str, str]:
    payload = {
        "title": title,
        "question": f"Question for {title}",
        "request_id": str(uuid4()),
    }
    response = browser.post(f"{BASE}/projects", json=payload, headers=ORIGIN)
    assert response.status_code == 201
    assert (
        browser.post(f"{BASE}/projects", json=payload, headers=ORIGIN).json()
        == response.json()
    )
    return response.json()


def conversation_path(project: dict[str, str]) -> str:
    return f"{BASE}/projects/{project['id']}/conversations/{project['conversation_id']}"


def test_projects_and_conversations_are_private_and_persist_across_sessions(
    provision: Provision,
) -> None:
    email = f"synthetic-{uuid4().hex}@example.com"
    other_email = f"synthetic-{uuid4().hex}@example.com"
    with (
        TestClient(app, base_url=settings.FRONTEND_HOST) as owner,
        TestClient(app, base_url=settings.FRONTEND_HOST) as other,
        TestClient(app, base_url=settings.FRONTEND_HOST) as fresh,
    ):
        assert fresh.get(f"{BASE}/projects").status_code == 401
        enroll(owner, email, provision)
        enroll(other, other_email, provision)
        owner_id = owner.get(f"{BASE}/session").json()
        stale_headers = {**ORIGIN, "X-Researcher-ID": owner_id}
        assert other.get(f"{BASE}/projects", headers=stale_headers).status_code == 401
        not_created = {
            "title": "Stale tab study",
            "question": "The previous Researcher's text",
            "request_id": str(uuid4()),
        }
        assert (
            other.post(
                f"{BASE}/projects", json=not_created, headers=stale_headers
            ).status_code
            == 401
        )
        assert other.post(f"{BASE}/logout", headers=stale_headers).status_code == 401
        assert other.get(f"{BASE}/session").status_code == 200
        first = create_project(owner, "Synthetic study A")
        second = create_project(owner, "Synthetic study B")
        foreign = create_project(other, "Synthetic study C")
        assert {project["id"] for project in owner.get(f"{BASE}/projects").json()} == {
            first["id"],
            second["id"],
        }
        assert [project["id"] for project in other.get(f"{BASE}/projects").json()] == [
            foreign["id"]
        ]
        path = conversation_path(first)
        message = {"content": "Saved synthetic follow-up", "request_id": str(uuid4())}
        assert fresh.get(path).status_code == 401
        assert (
            fresh.post(f"{path}/messages", json=message, headers=ORIGIN).status_code
            == 401
        )
        assert other.get(f"{BASE}/projects/{first['id']}").status_code == 404
        for browser, denied in (
            (other, path),
            (
                owner,
                f"{BASE}/projects/{second['id']}/conversations/{first['conversation_id']}",
            ),
            (
                owner,
                f"{BASE}/projects/{second['id']}/conversations/{foreign['conversation_id']}",
            ),
        ):
            assert browser.get(denied).status_code == 404
            assert (
                browser.post(
                    f"{denied}/messages", json=message, headers=ORIGIN
                ).status_code
                == 404
            )
        assert (
            owner.post(
                f"{path}/messages",
                json=message,
                headers={"Origin": "https://other.example"},
            ).status_code
            == 403
        )
        saved = owner.post(f"{path}/messages", json=message, headers=ORIGIN)
        assert saved.status_code == 201
        assert (
            owner.post(f"{path}/messages", json=message, headers=ORIGIN).json()
            == saved.json()
        )
        sign_in(fresh, email)
        history = fresh.get(path)
        assert history.status_code == 200
        assert [msg["content"] for msg in history.json()["messages"]] == [
            "Question for Synthetic study A",
            "Saved synthetic follow-up",
        ]
        old_cookie = owner.cookies.get("research_session")
        assert old_cookie
        assert owner.post(f"{BASE}/logout", headers=ORIGIN).status_code == 204
        assert (
            owner.get(
                path, headers={"Cookie": f"research_session={old_cookie}"}
            ).status_code
            == 401
        )
        assert fresh.get(path).status_code == 200


def test_operator_reset_revokes_sessions_and_preserves_projects(
    provision: Provision,
) -> None:
    email = f"synthetic-{uuid4().hex}@example.com"
    with TestClient(app, base_url=settings.FRONTEND_HOST) as browser:
        enroll(browser, email, provision)
        project = create_project(browser, "Synthetic study retained after reset")
        token = provision("reset", email)
        path = conversation_path(project)
        assert browser.get(path).status_code == 401
        credentials = {"email": email, "password": PASSWORD}
        assert (
            browser.post(f"{BASE}/login", json=credentials, headers=ORIGIN).status_code
            == 401
        )
        replacement = "new-synthetic-password"
        assert (
            browser.post(
                f"{BASE}/enroll",
                json={"token": token, "password": replacement},
                headers=ORIGIN,
            ).status_code
            == 204
        )
        assert (
            browser.post(f"{BASE}/login", json=credentials, headers=ORIGIN).status_code
            == 401
        )
        # The old cookie is still installed after enrollment activates the account.
        assert browser.get(path).status_code == 401
        assert (
            browser.post(
                f"{BASE}/login",
                json={"email": email, "password": replacement},
                headers=ORIGIN,
            ).status_code
            == 204
        )
        assert browser.get(path).json()["messages"][0]["content"] == (
            "Question for Synthetic study retained after reset"
        )
        provision("disable", email)
        assert browser.get(path).status_code == 401


def test_hosted_mode_starts_with_only_the_research_workspace(tmp_path: Path) -> None:
    env = {
        **os.environ,
        "PYTHONPATH": str(Path(__file__).resolve().parents[3]),
        "RESEARCH_WORKSPACE_ONLY": "true",
        "FRONTEND_HOST": "https://research.example.com",
        "PROJECT_NAME": "Research OS test",
        "DATABASE_URL": str(settings.DATABASE_URL),
        "SECRET_KEY": "synthetic-hosted-settings-secret-only",
        "FIRST_SUPERUSER": "unused-operator@example.com",
        "FIRST_SUPERUSER_PASSWORD": "synthetic-unused-password",
    }
    env.pop("FASTAPI_ENV", None)
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, col, delete
from app.main import app
from app.research import operator_cli

with TestClient(app, base_url="https://research.example.com") as client:
    home = client.get("/", follow_redirects=False)
    assert home.status_code == 307 and home.headers["location"] == "/workspace"
    paths = client.get("/api/v1/openapi.json").json()["paths"]
    assert "/api/v1/research/projects" in paths
    assert "/api/v1/chat/" not in paths
    assert "/api/v1/users/me" not in paths
    assert "/api/v1/login/access-token" not in paths
""",
        ],
        env=env,
        cwd=tmp_path,
        check=True,
    )


def wait_for_objective(browser: TestClient, path: str, status: str) -> dict:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        result = browser.get(path)
        assert result.status_code == 200
        if result.json()["status"] == status:
            return result.json()
        time.sleep(0.03)
    pytest.fail(f"Objective never reached {status}: {result.json()}")


def test_objective_saves_input_before_dispatch_and_reopens_progress(
    provision: Provision, fake_provider: FakeProviderState
) -> None:
    reply = "Compare the synthetic study assumptions before drafting a protocol."
    fake_provider.scripts.append(
        Script(match="synthetic discussion objective", chunks=[reply])
    )
    email = f"synthetic-{uuid4().hex}@example.com"
    with (
        TestClient(app, base_url=settings.FRONTEND_HOST) as browser,
        TestClient(app, base_url=settings.FRONTEND_HOST) as fresh,
    ):
        enroll(browser, email, provision)
        project = create_project(browser, "Synthetic objective study")
        path = conversation_path(project)
        workspace = browser.get(f"{path}/objectives")
        assert workspace.status_code == 200
        assert workspace.json()["latest"] is None
        assert workspace.json()["usage"]["remaining_attempts"] == 15
        body = {
            "request_id": str(uuid4()),
            "content": "Discuss the synthetic discussion objective",
        }
        assert (
            browser.post(
                f"{path}/objectives",
                json={**body, "kind": "nonexistent"},
                headers=ORIGIN,
            ).status_code
            == 422
        )
        assert (
            browser.post(
                f"{path}/objectives",
                json={**body, "options": {"model": "unapproved"}},
                headers=ORIGIN,
            ).status_code
            == 422
        )
        sign_in(fresh, email)
        input_at_dispatch = []

        def read_durable_input() -> None:
            response = fresh.get(path)
            assert response.status_code == 200
            input_at_dispatch.append(response.json()["messages"][-1]["content"])

        fake_provider.on_request = read_durable_input
        started = browser.post(f"{path}/objectives", json=body, headers=ORIGIN)
        assert started.status_code == 202
        assert started.json()["status"] == "queued"
        objective_id = started.json()["id"]

        finished = wait_for_objective(
            fresh, f"{path}/objectives/{objective_id}", "completed"
        )
        assert input_at_dispatch == [body["content"]]
        assert fresh.get(f"{path}/objectives").json()["latest"] == finished
        assert [event["kind"] for event in finished["events"]] == [
            "queued",
            "running",
            "step_completed",
            "dispatching",
            "step_completed",
            "completed",
        ]
        assert finished["events"][-2]["detail"] == reply
        replay = fresh.get(f"{path}/objectives/{objective_id}", params={"after": 3})
        assert replay.json()["events"] == finished["events"][3:]
        assert finished["usage"]["remaining_attempts"] == 14
        assert finished["usage"]["remaining_tokens"] == 59985
        assert (
            fake_provider.requests[0]["headers"]["authorization"] == "Bearer fake-key"
        )
        payload = fake_provider.requests[0]["body"]
        assert payload["model"] == "fake-model"
        assert payload["max_completion_tokens"] == 1600
        assert payload["messages"][-1]["content"] == body["content"]

        # A transport retry for the same start key returns the original objective.
        repeated = browser.post(f"{path}/objectives", json=body, headers=ORIGIN)
        assert repeated.json()["id"] == objective_id
        assert (
            browser.post(
                f"{path}/objectives",
                json={**body, "content": "Changed content"},
                headers=ORIGIN,
            ).status_code
            == 409
        )
        assert len(fake_provider.requests) == 1


def test_stop_preserves_the_checkpoint_and_suppresses_in_flight_reply(
    provision: Provision, fake_provider: FakeProviderState
) -> None:
    fake_provider.scripts.append(
        Script(
            match="synthetic stop", chunks=["unfinished ", "answer"], delay_seconds=1
        )
    )
    with (
        TestClient(app, base_url=settings.FRONTEND_HOST) as browser,
        TestClient(app, base_url=settings.FRONTEND_HOST) as other,
        TestClient(app, base_url=settings.FRONTEND_HOST) as fresh,
    ):
        email = f"synthetic-{uuid4().hex}@example.com"
        enroll(browser, email, provision)
        enroll(other, f"synthetic-{uuid4().hex}@example.com", provision)
        sign_in(fresh, email)
        project = create_project(browser, "Synthetic stop study")
        another_project = create_project(browser, "Second synthetic stop study")
        path = conversation_path(project)
        started = browser.post(
            f"{path}/objectives",
            json={"request_id": str(uuid4()), "content": "synthetic stop"},
            headers=ORIGIN,
        ).json()
        run_path = f"{path}/objectives/{started['id']}"
        deadline = time.monotonic() + 5
        while not fake_provider.requests and time.monotonic() < deadline:
            time.sleep(0.01)
        assert len(fake_provider.requests) == 1

        second = {"request_id": str(uuid4()), "content": "Another synthetic objective"}
        assert (
            browser.post(f"{path}/objectives", json=second, headers=ORIGIN).status_code
            == 409
        )
        assert other.get(run_path).status_code == 404
        assert other.post(f"{run_path}/stop", headers=ORIGIN).status_code == 404
        wrong_run_path = (
            f"{conversation_path(another_project)}/objectives/{started['id']}"
        )
        assert browser.get(wrong_run_path).status_code == 404
        assert browser.post(f"{wrong_run_path}/stop", headers=ORIGIN).status_code == 404
        stop = fresh.post(f"{run_path}/stop", headers=ORIGIN)
        assert stop.status_code == 200
        assert stop.json()["status"] == "stopped"
        assert stop.json()["provider_may_have_received_request"] is True
        assert [event["kind"] for event in stop.json()["events"]][-3:] == [
            "step_completed",
            "dispatching",
            "stopped",
        ]
        assert browser.post(f"{run_path}/stop", headers=ORIGIN).json() == stop.json()

        time.sleep(1.1)
        assert browser.get(run_path).json()["status"] == "stopped"
        assert [msg["content"] for msg in browser.get(path).json()["messages"]] == [
            "Question for Synthetic stop study",
            "synthetic stop",
        ]


def test_retry_uses_saved_steps_and_rejects_stale_requests(
    provision: Provision, fake_provider: FakeProviderState
) -> None:
    fake_provider.scripts.append(
        Script(
            match="synthetic retry",
            fail_status=503,
            fail_times=1,
            chunks=["Recovered answer"],
        )
    )
    with TestClient(app, base_url=settings.FRONTEND_HOST) as browser:
        enroll(browser, f"synthetic-{uuid4().hex}@example.com", provision)
        project = create_project(browser, "Synthetic retry study")
        path = conversation_path(project)
        start = {"request_id": str(uuid4()), "content": "synthetic retry"}
        started = browser.post(f"{path}/objectives", json=start, headers=ORIGIN).json()
        run_path = f"{path}/objectives/{started['id']}"
        failed = wait_for_objective(browser, run_path, "failed")
        assert failed["failure"] == "provider_failure"
        assert failed["usage"]["remaining_tokens"] == 56000
        assert failed["can_retry"] is True
        note = {"request_id": str(uuid4()), "content": "Independent researcher edit"}
        assert (
            browser.post(f"{path}/messages", json=note, headers=ORIGIN).status_code
            == 201
        )

        # Simulate the wall clock moving backwards between attempts.
        with Session(engine) as db:
            original = db.get(ResearchObjective, UUID(started["id"]))
            assert original is not None
            original.created_at += timedelta(minutes=1)
            db.commit()
        body = {"request_id": str(uuid4())}
        retry = browser.post(f"{run_path}/retry", json=body, headers=ORIGIN)
        assert retry.status_code == 202
        assert retry.json()["previous_id"] == started["id"]
        retried_path = f"{path}/objectives/{retry.json()['id']}"
        finished = wait_for_objective(browser, retried_path, "completed")
        assert browser.get(f"{path}/objectives").json()["latest"] == finished
        assert browser.get(run_path).json()["can_retry"] is False
        replayed_start = browser.post(f"{path}/objectives", json=start, headers=ORIGIN)
        assert replayed_start.json()["id"] == started["id"]
        assert replayed_start.json()["can_retry"] is False
        assert [
            event["step"]
            for event in finished["events"]
            if event["kind"] == "step_completed"
        ] == [
            "prepare",
            "respond",
        ]
        assert (
            browser.post(f"{run_path}/retry", json=body, headers=ORIGIN).json()["id"]
            == finished["id"]
        )
        stale = {"request_id": str(uuid4())}
        assert (
            browser.post(f"{run_path}/retry", json=stale, headers=ORIGIN).status_code
            == 409
        )
        assert len(fake_provider.requests) == 2
        assert [msg["content"] for msg in browser.get(path).json()["messages"]] == [
            "Question for Synthetic retry study",
            "synthetic retry",
            note["content"],
            "Recovered answer",
        ]


@pytest.mark.parametrize(
    ("marker", "reason"),
    [
        ("MISSING_INFORMATION", "missing_information"),
        ("CONSEQUENTIAL_CHOICE", "consequential_choice"),
        ("SCOPE_EXPANSION", "scope_expansion"),
    ],
)
def test_objective_waits_for_explicit_researcher_input(
    provision: Provision, fake_provider: FakeProviderState, marker: str, reason: str
) -> None:
    fake_provider.scripts.extend(
        [
            Script(
                match="synthetic paused objective",
                chunks=[f"{marker}\nWhich analysis window should I consider?"],
            ),
            Script(
                match="Use the 30-day window",
                chunks=["Here is a discussion of the 30-day window."],
            ),
        ]
    )
    with TestClient(app, base_url=settings.FRONTEND_HOST) as browser:
        enroll(browser, f"synthetic-{uuid4().hex}@example.com", provision)
        project = create_project(browser, "Synthetic paused study")
        path = conversation_path(project)
        objective = {
            "request_id": str(uuid4()),
            "content": "synthetic paused objective",
        }
        started = browser.post(
            f"{path}/objectives", json=objective, headers=ORIGIN
        ).json()
        run_path = f"{path}/objectives/{started['id']}"
        paused = wait_for_objective(browser, run_path, "waiting_for_input")
        assert paused["failure"] == reason
        assert (
            paused["events"][-1]["detail"] == "Which analysis window should I consider?"
        )
        note = {"request_id": str(uuid4()), "content": "I recorded a separate note."}
        assert (
            browser.post(f"{path}/messages", json=note, headers=ORIGIN).status_code
            == 201
        )
        assert browser.get(run_path).json()["status"] == "waiting_for_input"
        assert len(fake_provider.requests) == 1

        response = {"request_id": str(uuid4()), "content": "Use the 30-day window"}
        continuation = browser.post(f"{run_path}/resume", json=response, headers=ORIGIN)
        assert continuation.status_code == 202
        continue_path = f"{path}/objectives/{continuation.json()['id']}"
        finished = wait_for_objective(browser, continue_path, "completed")
        assert finished["previous_id"] == started["id"]
        assert (
            "Use the 30-day window"
            in fake_provider.requests[1]["body"]["messages"][-1]["content"]
        )
        assert (
            browser.post(f"{run_path}/resume", json=response, headers=ORIGIN).json()[
                "id"
            ]
            == finished["id"]
        )
        assert len(fake_provider.requests) == 2


def test_quota_exhaustion_blocks_dispatch_and_preserves_project_editing(
    provision: Provision, fake_provider: FakeProviderState
) -> None:
    with TestClient(app, base_url=settings.FRONTEND_HOST) as browser:
        enroll(browser, f"synthetic-{uuid4().hex}@example.com", provision)
        project = create_project(browser, "Synthetic quota study")
        path = conversation_path(project)
        for index in range(15):
            body = {
                "request_id": str(uuid4()),
                "content": f"Synthetic quota objective {index}",
            }
            response = browser.post(f"{path}/objectives", json=body, headers=ORIGIN)
            assert response.status_code == 202
            wait_for_objective(
                browser, f"{path}/objectives/{response.json()['id']}", "completed"
            )
        response = browser.post(
            f"{path}/objectives",
            json={"request_id": str(uuid4()), "content": "Over-quota request"},
            headers=ORIGIN,
        )
        run_path = f"{path}/objectives/{response.json()['id']}"
        failed = wait_for_objective(browser, run_path, "failed")
        assert failed["failure"] == "quota_exhausted"
        assert failed["retry_after"] == failed["usage"]["reset_at"]
        assert failed["usage"]["remaining_attempts"] == 0
        assert failed["can_retry"] is False
        assert len(fake_provider.requests) == 15
        assert (
            browser.post(
                f"{run_path}/retry", json={"request_id": str(uuid4())}, headers=ORIGIN
            ).status_code
            == 409
        )
        note = {
            "request_id": str(uuid4()),
            "content": "Progress saved during quota exhaustion",
        }
        assert (
            browser.post(f"{path}/messages", json=note, headers=ORIGIN).status_code
            == 201
        )
        assert browser.get(path).json()["messages"][-1]["content"] == note["content"]


def test_rate_limit_has_retry_time_and_unapproved_provider_does_not_dispatch(
    provision: Provision,
    fake_provider: FakeProviderState,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_provider.scripts.append(Script(match="synthetic rate limit", fail_status=429))
    with TestClient(app, base_url=settings.FRONTEND_HOST) as browser:
        enroll(browser, f"synthetic-{uuid4().hex}@example.com", provision)
        project = create_project(browser, "Synthetic provider study")
        path = conversation_path(project)
        body = {
            "request_id": str(uuid4()),
            "content": "synthetic rate limit",
        }
        objectives = f"{path}/objectives"
        response = browser.post(objectives, json=body, headers=ORIGIN)
        run_path = f"{objectives}/{response.json()['id']}"
        failed = wait_for_objective(browser, run_path, "failed")
        assert failed["failure"] == "rate_limited"
        assert failed["retry_after"]
        assert failed["can_retry"] is False
        assert (
            browser.post(
                f"{run_path}/retry", json={"request_id": str(uuid4())}, headers=ORIGIN
            ).status_code
            == 409
        )

        monkeypatch.setattr(settings, "LLM_CHAT_MODEL", "unapproved-model")
        body = {
            "request_id": str(uuid4()),
            "content": "Attempt unapproved configuration",
        }
        response = browser.post(objectives, json=body, headers=ORIGIN)
        failed = wait_for_objective(
            browser, f"{objectives}/{response.json()['id']}", "failed"
        )
        assert failed["failure"] == "provider_unavailable"
        assert failed["usage"]["remaining_attempts"] == 14
        assert len(fake_provider.requests) == 1


def test_partial_provider_stream_does_not_save_a_reply(
    provision: Provision, fake_provider: FakeProviderState
) -> None:
    fake_provider.scripts.append(
        Script(
            match="synthetic interrupted stream",
            raw_data=['{"choices":[{"delta":{"content":"Unfinished provider text"}}]}'],
        )
    )
    with TestClient(app, base_url=settings.FRONTEND_HOST) as browser:
        enroll(browser, f"synthetic-{uuid4().hex}@example.com", provision)
        project = create_project(browser, "Synthetic interrupted study")
        path = conversation_path(project)
        objective = {
            "request_id": str(uuid4()),
            "content": "synthetic interrupted stream",
        }
        response = browser.post(f"{path}/objectives", json=objective, headers=ORIGIN)
        assert response.status_code == 202
        failed = wait_for_objective(
            browser, f"{path}/objectives/{response.json()['id']}", "failed"
        )
        assert failed["failure"] == "provider_failure"
        assert failed["can_retry"] is True
        assert failed["provider_may_have_received_request"] is True
        assert all(
            msg["author"] == "researcher"
            for msg in browser.get(path).json()["messages"]
        )
