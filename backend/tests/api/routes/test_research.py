import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.research import operator_cli

BASE = f"{settings.API_V1_STR}/research"
ORIGIN = {"Origin": settings.FRONTEND_HOST}
PASSWORD = "synthetic-researcher-password"


Provision = Callable[[str, str], str]


@pytest.fixture
def provision(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Provision:
    def run(action: str, email: str) -> str:
        with monkeypatch.context() as cli:
            cli.setattr(sys, "argv", ["app.research.operator_cli", action, email])
            operator_cli.main()
        return capsys.readouterr().out.strip()

    return run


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
