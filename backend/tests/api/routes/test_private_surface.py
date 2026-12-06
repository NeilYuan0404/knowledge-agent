from datetime import timedelta

import jwt
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.core.security import ALGORITHM, create_access_token
from tests.utils.user import create_random_user


def test_private_api_surface(client: TestClient) -> None:
    paths = client.get(f"{settings.API_V1_STR}/openapi.json").json()["paths"]
    prefix = settings.API_V1_STR
    project = f"{prefix}/research/projects/{{project_id}}"
    conversation = f"{project}/conversations/{{conversation_id}}"
    objectives = f"{conversation}/objectives"
    output = f"{project}/outputs/{{output_id}}"
    assert set(paths) == {
        f"{prefix}/chat/",
        f"{prefix}/login/access-token",
        f"{prefix}/login/test-token",
        f"{prefix}/users/me",
        f"{prefix}/users/me/password",
        f"{prefix}/utils/health-check/",
        f"{prefix}/research/session",
        f"{prefix}/research/enroll",
        f"{prefix}/research/login",
        f"{prefix}/research/logout",
        f"{prefix}/research/projects",
        f"{prefix}/research/projects/{{project_id}}",
        f"{prefix}/research/projects/{{project_id}}/conversations/{{conversation_id}}",
        f"{prefix}/research/projects/{{project_id}}/conversations/{{conversation_id}}/messages",
        objectives,
        f"{objectives}/{{objective_id}}",
        f"{objectives}/{{objective_id}}/stop",
        f"{objectives}/{{objective_id}}/retry",
        f"{objectives}/{{objective_id}}/resume",
        f"{objectives}/{{objective_id}}/material-context",
        f"{project}/materials",
        f"{project}/materials/{{material_id}}/file",
        f"{project}/material-grants",
        f"{project}/material-grants/{{grant_id}}/revoke",
        f"{project}/material-context",
        f"{project}/literature/searches",
        f"{project}/literature/sources/{{source_id}}",
        f"{project}/memory",
        f"{project}/memory/proposals",
        f"{project}/memory/confirmations",
        f"{project}/outputs",
        output,
        f"{output}/edits",
        f"{output}/applications",
        f"{output}/restorations",
        f"{output}/reviews",
    }
    assert set(paths[f"{prefix}/users/me"]) == {"get", "patch"}


def test_profile_requires_login(client: TestClient) -> None:
    response = client.get(f"{settings.API_V1_STR}/users/me")
    assert response.status_code == 401


def test_health_check(client: TestClient) -> None:
    response = client.get(f"{settings.API_V1_STR}/utils/health-check/")
    assert response.status_code == 200
    assert response.json() is True


def get_profile(client: TestClient, token: str) -> int:
    response = client.get(
        f"{settings.API_V1_STR}/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    return response.status_code


def test_profile_refuses_a_token_not_signed_by_this_server(
    client: TestClient, db: Session
) -> None:
    user = create_random_user(db)
    forged = jwt.encode({"sub": str(user.id)}, "another-key", algorithm=ALGORITHM)
    assert get_profile(client, forged) == 403


def test_profile_refuses_a_token_for_a_deleted_user(
    client: TestClient, db: Session
) -> None:
    user = create_random_user(db)
    token = create_access_token(user.id, timedelta(minutes=5))
    db.delete(user)
    db.commit()
    assert get_profile(client, token) == 404


def test_profile_refuses_an_inactive_user(client: TestClient, db: Session) -> None:
    user = create_random_user(db)
    user.is_active = False
    db.add(user)
    db.commit()
    token = create_access_token(user.id, timedelta(minutes=5))
    assert get_profile(client, token) == 400
