from fastapi.testclient import TestClient

from app.core.config import settings


def test_private_api_surface(client: TestClient) -> None:
    paths = client.get(f"{settings.API_V1_STR}/openapi.json").json()["paths"]
    prefix = settings.API_V1_STR
    assert set(paths) == {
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
