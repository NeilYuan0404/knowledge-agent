from collections.abc import Generator

from tests.database import use_test_database

# Before the imports below: app.core.db binds its engine to this database.
use_test_database("test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import Session  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.db import engine  # noqa: E402
from app.main import app  # noqa: E402
from tests.fake_provider import FakeProviderServer, FakeProviderState  # noqa: E402
from tests.utils.user import authentication_token_from_email  # noqa: E402
from tests.utils.utils import get_superuser_token_headers  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def db() -> Generator[Session]:
    with Session(engine) as session:
        yield session


@pytest.fixture(scope="session", autouse=True)
def fake_provider_server() -> Generator[FakeProviderServer]:
    """Point the app at the fake model provider for the whole test run."""
    server = FakeProviderServer()
    server.start()
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(settings, "LLM_BASE_URL", server.base_url)
        mp.setattr(settings, "LLM_API_KEY", "fake-key")
        mp.setattr(settings, "LLM_CHAT_MODEL", "fake-model")
        yield server
    server.stop()


@pytest.fixture
def fake_provider(fake_provider_server: FakeProviderServer) -> FakeProviderState:
    """The fake provider's scripts and received requests, reset per test."""
    fake_provider_server.state.reset()
    return fake_provider_server.state


@pytest.fixture(scope="module")
def client() -> Generator[TestClient]:
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def superuser_token_headers(client: TestClient) -> dict[str, str]:
    return get_superuser_token_headers(client)


@pytest.fixture(scope="module")
def normal_user_token_headers(client: TestClient, db: Session) -> dict[str, str]:
    return authentication_token_from_email(
        client=client, email=settings.EMAIL_TEST_USER, db=db
    )
