from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, delete

from app.core.config import settings
from app.models import ModelRequest

USAGE_URL = f"{settings.API_V1_STR}/usage/"


def model_request(
    created_at: datetime, input_tokens: int, output_tokens: int, estimated: bool
) -> ModelRequest:
    return ModelRequest(
        created_at=created_at,
        model="fake-model",
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        estimated=estimated,
        outcome="completed",
    )


@pytest.fixture(autouse=True)
def no_model_requests(db: Session) -> None:
    db.execute(delete(ModelRequest))
    db.commit()


def test_usage_requires_login(client: TestClient) -> None:
    assert client.get(USAGE_URL).status_code == 401


def test_usage_totals_this_months_tokens_excluding_earlier_months(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    now = datetime.now(UTC)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    db.add(model_request(month_start, 100, 20, estimated=False))
    db.add(model_request(now, 300, 45, estimated=False))
    # The last second of the previous month, and an estimate there.
    db.add(model_request(month_start - timedelta(seconds=1), 5000, 900, True))
    db.commit()

    response = client.get(USAGE_URL, headers=superuser_token_headers)

    assert response.status_code == 200
    usage = response.json()
    assert usage["tokens_used"] == 465
    assert usage["approximate"] is False
    assert datetime.fromisoformat(usage["period_start"]) == month_start
    assert datetime.fromisoformat(usage["period_end"]) > now


def test_usage_is_approximate_when_any_figure_this_month_is_estimated(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    db.add(model_request(datetime.now(UTC), 100, 20, estimated=False))
    db.add(model_request(datetime.now(UTC), 50, 10, estimated=True))
    db.commit()

    usage = client.get(USAGE_URL, headers=superuser_token_headers).json()

    assert usage["tokens_used"] == 180
    assert usage["approximate"] is True


def test_usage_with_no_requests_this_month_is_zero(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    usage = client.get(USAGE_URL, headers=superuser_token_headers).json()

    assert (usage["tokens_used"], usage["approximate"]) == (0, False)
