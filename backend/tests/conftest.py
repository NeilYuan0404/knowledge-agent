from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, col, delete

from app.core.config import settings
from app.core.db import engine, init_db
from app.main import app
from app.models import User
from tests.fake_provider import FakeProviderServer, FakeProviderState
from tests.utils.user import authentication_token_from_email
from tests.utils.utils import get_superuser_token_headers


@pytest.fixture(scope="session", autouse=True)
def db() -> Generator[Session]:
    with Session(engine) as session:
        init_db(session)
        yield session
        # Keep the superuser: the dev app and Playwright log in with it.
        statement = delete(User).where(col(User.email) != settings.FIRST_SUPERUSER)
        session.execute(statement)
        session.commit()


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
