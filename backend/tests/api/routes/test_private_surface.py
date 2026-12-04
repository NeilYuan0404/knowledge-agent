import uuid
from collections.abc import Callable
from datetime import timedelta

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.core.security import ALGORITHM, create_access_token
from tests.utils.user import create_random_user


def test_private_api_surface(client: TestClient) -> None:
    paths = client.get(f"{settings.API_V1_STR}/openapi.json").json()["paths"]
    prefix = settings.API_V1_STR
    assert set(paths) == {
        f"{prefix}/chat/",
        f"{prefix}/login/access-token",
        f"{prefix}/login/test-token",
        f"{prefix}/users/me",
        f"{prefix}/users/me/password",
        f"{prefix}/utils/health-check/",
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
    return profile_response(client, token).status_code


def profile_response(client: TestClient, token: str) -> httpx.Response:
    return client.get(
        f"{settings.API_V1_STR}/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )


@pytest.mark.parametrize(
    "make_token",
    [
        pytest.param(
            lambda user_id: jwt.encode(
                {"sub": str(user_id)}, "another-key", algorithm=ALGORITHM
            ),
            id="not signed by this server",
        ),
        pytest.param(
            lambda user_id: create_access_token(user_id, timedelta(minutes=-1)),
            id="expired",
        ),
        pytest.param(lambda _user_id: "not-a-token", id="malformed"),
    ],
)
def test_profile_answers_a_token_it_cannot_validate_with_401(
    client: TestClient, db: Session, make_token: Callable[[uuid.UUID], str]
) -> None:
    user = create_random_user(db)
    response = profile_response(client, make_token(user.id))
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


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
