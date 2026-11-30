from fastapi.testclient import TestClient

from app.core.config import settings


def test_development_user_creation_is_disabled(client: TestClient) -> None:
    response = client.post(
        f"{settings.API_V1_STR}/private/users/",
        json={
            "email": "visitor@example.com",
            "password": "password123",
            "full_name": "Visitor",
        },
    )
    assert response.status_code == 404
