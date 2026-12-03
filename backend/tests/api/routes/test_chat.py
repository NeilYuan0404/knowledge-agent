import json
import logging
import time
from collections.abc import Generator
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from tests.fake_provider import FakeProviderState, Script
from tests.utils.server import BackgroundServer

CHAT_URL = f"{settings.API_V1_STR}/chat/"


def parse_sse(body: str) -> list[tuple[str, Any]]:
    """Parse a text/event-stream body into (event, data) pairs."""
    events = []
    for block in body.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((fields.get("event", "message"), json.loads(fields["data"])))
    return events


def owner(content: str) -> dict[str, str]:
    return {"author": "owner", "content": content}


def assistant(content: str) -> dict[str, str]:
    return {"author": "assistant", "content": content}


def test_chat_requires_login(client: TestClient) -> None:
    response = client.post(CHAT_URL, json={"messages": [owner("Hello")]})
    assert response.status_code == 401


def test_reply_streams_as_text_deltas_then_a_final_event(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    fake_provider: FakeProviderState,
) -> None:
    fake_provider.scripts.append(Script(match="Hello", chunks=["Hi ", "there", "!"]))
    response = client.post(
        CHAT_URL, headers=superuser_token_headers, json={"messages": [owner("Hello")]}
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(response.text)
    assert events == [
        ("delta", {"text": "Hi "}),
        ("delta", {"text": "there"}),
        ("delta", {"text": "!"}),
        ("done", {}),
    ]


def test_provider_receives_the_phase_1_system_prompt_and_configured_model(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    fake_provider: FakeProviderState,
) -> None:
    client.post(
        CHAT_URL,
        headers=superuser_token_headers,
        json={"messages": [owner("Where have I used RDMA?")]},
    )

    [received] = fake_provider.requests
    assert received["headers"]["authorization"] == "Bearer fake-key"
    assert received["body"]["model"] == "fake-model"
    assert received["body"]["stream"] is True
    system, *rest = received["body"]["messages"]
    assert system["role"] == "system"
    assert "own experience" in system["content"]
    assert "Articles are not connected yet" in system["content"]
    assert rest == [{"role": "user", "content": "Where have I used RDMA?"}]


def test_follow_up_messages_include_the_earlier_messages(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    fake_provider: FakeProviderState,
) -> None:
    conversation = [owner("What is RDMA?"), assistant("Remote DMA."), owner("Why?")]
    client.post(
        CHAT_URL, headers=superuser_token_headers, json={"messages": conversation}
    )

    [received] = fake_provider.requests
    assert received["body"]["messages"][1:] == [
        {"role": "user", "content": "What is RDMA?"},
        {"role": "assistant", "content": "Remote DMA."},
        {"role": "user", "content": "Why?"},
    ]


@pytest.mark.parametrize(
    "messages",
    [
        pytest.param([], id="empty"),
        pytest.param([owner("Hi"), assistant("Hello")], id="last-from-assistant"),
    ],
)
def test_conversations_not_ending_with_an_owner_message_are_refused(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    fake_provider: FakeProviderState,
    messages: list[dict[str, str]],
) -> None:
    response = client.post(
        CHAT_URL, headers=superuser_token_headers, json={"messages": messages}
    )

    assert response.status_code == 422
    assert fake_provider.requests == []


SECRET = "my-private-question-7f3a"


@pytest.mark.parametrize(
    ("script", "outcome", "error_class"),
    [
        pytest.param(
            Script(match=SECRET, chunks=[f"echo {SECRET}"]),
            "completed",
            None,
            id="ok",
        ),
        pytest.param(
            Script(match=SECRET, fail_status=500),
            "provider_error",
            "HTTPStatusError",
            id="error",
        ),
        pytest.param(
            Script(match=SECRET, chunks=[SECRET, SECRET], delay_seconds=1),
            "provider_error",
            "ReadTimeout",
            id="timeout",
        ),
        pytest.param(
            Script(
                match=SECRET,
                raw_data=[f'{{"not": "{SECRET}'],
            ),
            "provider_error",
            "ValidationError",
            id="malformed",
        ),
    ],
)
def test_logs_contain_metadata_but_never_message_content(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    fake_provider: FakeProviderState,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    script: Script,
    outcome: str,
    error_class: str | None,
) -> None:
    monkeypatch.setattr(settings, "LLM_TIMEOUT_SECONDS", 0.2)
    fake_provider.scripts.append(script)
    caplog.set_level(logging.DEBUG)

    client.post(
        CHAT_URL,
        headers=superuser_token_headers,
        json={"messages": [owner(f"About {SECRET}"), assistant(SECRET), owner(SECRET)]},
    )

    assert SECRET not in caplog.text
    [record] = [r for r in caplog.records if r.name == "app.chat"]
    assert record.model == "fake-model"  # type: ignore[attr-defined]
    assert record.outcome == outcome  # type: ignore[attr-defined]
    assert record.error_class == error_class  # type: ignore[attr-defined]


def test_provider_failure_ends_the_stream_with_an_error_event(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    fake_provider: FakeProviderState,
) -> None:
    fake_provider.scripts.append(Script(match="Hello", fail_status=503))
    response = client.post(
        CHAT_URL, headers=superuser_token_headers, json={"messages": [owner("Hello")]}
    )

    assert parse_sse(response.text) == [("error", {"kind": "provider_error"})]


def test_provider_timeout_ends_the_stream_with_an_error_event(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    fake_provider: FakeProviderState,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "LLM_TIMEOUT_SECONDS", 0.2)
    fake_provider.scripts.append(
        Script(match="Hello", chunks=["Too ", "slow"], delay_seconds=1)
    )
    response = client.post(
        CHAT_URL, headers=superuser_token_headers, json={"messages": [owner("Hello")]}
    )

    assert parse_sse(response.text) == [
        ("delta", {"text": "Too "}),
        ("error", {"kind": "provider_error"}),
    ]


@pytest.mark.parametrize(
    "raw_data",
    [
        pytest.param(["{not json"], id="not-json"),
        pytest.param(['"just a string"'], id="string"),
        pytest.param(["[]"], id="list"),
        pytest.param(['{"choices": "not a list"}'], id="choices-not-a-list"),
        pytest.param(
            ['{"choices": [{"delta": {"content": 42}}]}'], id="content-not-text"
        ),
    ],
)
def test_unexpected_provider_stream_ends_with_an_error_event(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    fake_provider: FakeProviderState,
    raw_data: list[str],
) -> None:
    fake_provider.scripts.append(Script(match="Hello", raw_data=raw_data))
    response = client.post(
        CHAT_URL, headers=superuser_token_headers, json={"messages": [owner("Hello")]}
    )

    assert parse_sse(response.text) == [("error", {"kind": "provider_error"})]


@pytest.fixture(scope="module")
def live_server() -> Generator[str]:
    """The app on a real socket: the test client cannot disconnect mid-stream."""
    server = BackgroundServer(app)
    server.start()
    yield server.url
    server.stop()


def test_disconnecting_mid_reply_is_logged_as_stopped(
    live_server: str,
    superuser_token_headers: dict[str, str],
    fake_provider: FakeProviderState,
    caplog: pytest.LogCaptureFixture,
) -> None:
    fake_provider.scripts.append(
        Script(match="Hello", chunks=["First ", "never sent"], delay_seconds=5)
    )
    caplog.set_level(logging.INFO)

    with httpx.stream(
        "POST",
        live_server + CHAT_URL,
        headers=superuser_token_headers,
        json={"messages": [owner("Hello")]},
    ) as response:
        first_line = next(response.iter_lines())
        assert first_line == "event: delta"
    # Leaving the block closes the connection while the reply is still coming.

    deadline = time.monotonic() + 3
    records: list[logging.LogRecord] = []
    while not records and time.monotonic() < deadline:
        records = [r for r in caplog.records if r.name == "app.chat"]
        time.sleep(0.05)
    [record] = records
    assert record.outcome == "stopped"  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    "script",
    [
        pytest.param(Script(match="Hello", fail_status=500), id="error"),
        pytest.param(Script(match="Hello", fail_status=503), id="unavailable"),
        pytest.param(
            Script(match="Hello", chunks=["Too ", "slow"], delay_seconds=1),
            id="timeout",
        ),
    ],
)
def test_a_failed_provider_call_is_never_retried(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    fake_provider: FakeProviderState,
    monkeypatch: pytest.MonkeyPatch,
    script: Script,
) -> None:
    monkeypatch.setattr(settings, "LLM_TIMEOUT_SECONDS", 0.2)
    fake_provider.scripts.append(script)
    response = client.post(
        CHAT_URL, headers=superuser_token_headers, json={"messages": [owner("Hello")]}
    )

    assert parse_sse(response.text)[-1] == ("error", {"kind": "provider_error"})
    # Give a retry, if there were one, time to reach the provider.
    time.sleep(0.5)
    assert len(fake_provider.requests) == 1
