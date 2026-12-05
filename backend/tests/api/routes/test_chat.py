import json
import logging
import time
from collections.abc import Callable, Generator
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlmodel import Session, delete, select, text

from app import usage
from app.core.config import settings
from app.main import app
from app.models import ModelRequest
from tests.fake_provider import FakeProviderState, Script, Usage
from tests.utils.server import BackgroundServer

CHAT_URL = f"{settings.API_V1_STR}/chat/"


def parse_sse(body: str) -> list[tuple[str, Any]]:
    """Parse a text/event-stream body into (event, data) pairs."""
    events = []
    for block in body.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((fields.get("event", "message"), json.loads(fields["data"])))
    return events


def without_usage(events: list[tuple[str, Any]]) -> list[tuple[str, Any]]:
    """The events, leaving out the usage that final events carry."""
    return [
        (name, {k: v for k, v in data.items() if k != "usage"}) for name, data in events
    ]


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
    events = without_usage(parse_sse(response.text))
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

    assert without_usage(parse_sse(response.text)) == [
        ("error", {"kind": "provider_error"})
    ]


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

    assert without_usage(parse_sse(response.text)) == [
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

    assert without_usage(parse_sse(response.text)) == [
        ("error", {"kind": "provider_error"})
    ]


@pytest.fixture(scope="module")
def live_server() -> Generator[str]:
    """The app on a real socket: the test client cannot disconnect mid-stream."""
    server = BackgroundServer(app)
    server.start()
    yield server.url
    server.stop()


def test_disconnecting_mid_reply_records_the_usage_so_far_as_stopped(
    live_server: str,
    superuser_token_headers: dict[str, str],
    fake_provider: FakeProviderState,
    model_requests: Callable[[], list[ModelRequest]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    # The provider reports usage only at the end, which never comes.
    fake_provider.scripts.append(
        Script(match="Hello", chunks=["x" * 40, "never sent"], delay_seconds=5)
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

    # The server records the row, then logs: wait for both.
    deadline = time.monotonic() + 3
    rows: list[ModelRequest] = []
    logged: list[logging.LogRecord] = []
    while not (rows and logged) and time.monotonic() < deadline:
        rows = model_requests()
        logged = [r for r in caplog.records if r.name == "app.chat"]
        time.sleep(0.05)
    [row] = rows
    assert row.outcome == "stopped"
    assert row.estimated is True
    # The 40 characters received: about 10 tokens.
    assert row.output_tokens == 10
    assert row.input_tokens > 0
    [record] = logged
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

    assert without_usage(parse_sse(response.text))[-1] == (
        "error",
        {"kind": "provider_error"},
    )
    # Give a retry, if there were one, time to reach the provider.
    time.sleep(0.5)
    assert len(fake_provider.requests) == 1


@pytest.fixture
def model_requests(db: Session) -> Callable[[], list[ModelRequest]]:
    """Starts with no recorded model requests; returns how to read them."""
    db.execute(delete(ModelRequest))
    db.commit()

    def read() -> list[ModelRequest]:
        db.expire_all()
        return list(db.exec(select(ModelRequest)).all())

    return read


def test_a_completed_reply_records_its_token_usage(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    fake_provider: FakeProviderState,
    model_requests: Callable[[], list[ModelRequest]],
) -> None:
    fake_provider.scripts.append(
        Script(match="Hello", usage=Usage(prompt_tokens=120, completion_tokens=34))
    )
    client.post(
        CHAT_URL, headers=superuser_token_headers, json={"messages": [owner("Hello")]}
    )

    [row] = model_requests()
    assert row.model == "fake-model"
    assert (row.input_tokens, row.output_tokens) == (120, 34)
    assert row.estimated is False
    assert row.outcome == "completed"


def test_a_provider_error_is_recorded_as_one(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    fake_provider: FakeProviderState,
    model_requests: Callable[[], list[ModelRequest]],
) -> None:
    fake_provider.scripts.append(Script(match="Hello", fail_status=500))
    client.post(
        CHAT_URL, headers=superuser_token_headers, json={"messages": [owner("Hello")]}
    )

    [row] = model_requests()
    assert row.outcome == "provider_error"
    # The provider refused the request, so it used no tokens.
    assert (row.input_tokens, row.output_tokens, row.estimated) == (0, 0, False)


def test_usage_the_provider_does_not_report_is_estimated_and_flagged(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    fake_provider: FakeProviderState,
    model_requests: Callable[[], list[ModelRequest]],
) -> None:
    # 400 ASCII characters: about 100 tokens.
    fake_provider.scripts.append(Script(match="Hello", chunks=["x" * 400], usage=None))
    client.post(
        CHAT_URL, headers=superuser_token_headers, json={"messages": [owner("Hello")]}
    )

    [row] = model_requests()
    assert row.outcome == "completed"
    assert row.estimated is True
    assert row.output_tokens == 100
    # At least the system prompt, which is several hundred characters.
    assert row.input_tokens > 50


def test_chinese_text_is_estimated_at_about_a_token_per_character(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    fake_provider: FakeProviderState,
    model_requests: Callable[[], list[ModelRequest]],
) -> None:
    fake_provider.scripts.append(
        Script(match="Hello", chunks=["远程直接内存访问"], usage=None)
    )
    client.post(
        CHAT_URL, headers=superuser_token_headers, json={"messages": [owner("Hello")]}
    )

    [row] = model_requests()
    assert row.output_tokens == 8


def test_thinking_tokens_reported_only_in_the_total_count_as_output(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    fake_provider: FakeProviderState,
    model_requests: Callable[[], list[ModelRequest]],
) -> None:
    # Gemini's shape: completion_tokens leaves out the thinking tokens.
    usage = '{"prompt_tokens": 7, "completion_tokens": 1, "total_tokens": 93}'
    fake_provider.scripts.append(
        Script(
            match="Hello",
            raw_data=[
                '{"choices": [{"delta": {"content": "Hi"}}]}',
                f'{{"choices": [], "usage": {usage}}}',
                "[DONE]",
            ],
        )
    )
    client.post(
        CHAT_URL, headers=superuser_token_headers, json={"messages": [owner("Hello")]}
    )

    [row] = model_requests()
    assert (row.input_tokens, row.output_tokens, row.estimated) == (7, 86, False)


@pytest.mark.usefixtures("model_requests")
def test_the_final_event_carries_this_months_usage_including_the_reply(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    fake_provider: FakeProviderState,
) -> None:
    fake_provider.scripts.append(
        Script(match="Hello", usage=Usage(prompt_tokens=120, completion_tokens=34))
    )
    # Fails after the provider took the request, so it used (estimated) tokens.
    fake_provider.scripts.append(Script(match="Fail", raw_data=["{not json"]))

    first = client.post(
        CHAT_URL, headers=superuser_token_headers, json={"messages": [owner("Hello")]}
    )
    second = client.post(
        CHAT_URL, headers=superuser_token_headers, json={"messages": [owner("Fail")]}
    )

    done = parse_sse(first.text)[-1]
    assert done[0] == "done"
    assert done[1]["usage"]["tokens_used"] == 154
    assert done[1]["usage"]["approximate"] is False
    error = parse_sse(second.text)[-1]
    assert error[0] == "error"
    assert error[1]["usage"]["tokens_used"] > 154
    assert error[1]["usage"]["approximate"] is True


DB_SECRET = "db-private-question-9c2e"


def test_no_message_content_is_stored_anywhere_in_the_database(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    fake_provider: FakeProviderState,
    db: Session,
) -> None:
    fake_provider.scripts.append(
        Script(match=DB_SECRET, chunks=[f"echo {DB_SECRET}"], usage=None)
    )
    client.post(
        CHAT_URL,
        headers=superuser_token_headers,
        json={"messages": [owner(DB_SECRET), assistant(DB_SECRET), owner(DB_SECRET)]},
    )

    tables = db.execute(
        text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    ).scalars()
    for table in tables:
        rows = db.execute(text(f'SELECT row_to_json(t)::text FROM "{table}" t'))
        assert all(DB_SECRET not in row for row in rows.scalars()), table


def test_nothing_is_recorded_when_no_provider_is_configured(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    model_requests: Callable[[], list[ModelRequest]],
) -> None:
    monkeypatch.setattr(settings, "LLM_BASE_URL", None)
    response = client.post(
        CHAT_URL, headers=superuser_token_headers, json={"messages": [owner("Hello")]}
    )

    assert without_usage(parse_sse(response.text)) == [
        ("error", {"kind": "provider_error"})
    ]
    assert model_requests() == []


def test_usage_reported_with_a_missing_count_is_estimated_not_an_error(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    fake_provider: FakeProviderState,
    model_requests: Callable[[], list[ModelRequest]],
) -> None:
    usage = '{"prompt_tokens": 7, "completion_tokens": null}'
    fake_provider.scripts.append(
        Script(
            match="Hello",
            raw_data=[
                f'{{"choices": [{{"delta": {{"content": "Hi"}}}}], "usage": {usage}}}',
                "[DONE]",
            ],
        )
    )
    response = client.post(
        CHAT_URL, headers=superuser_token_headers, json={"messages": [owner("Hello")]}
    )

    assert without_usage(parse_sse(response.text)) == [
        ("delta", {"text": "Hi"}),
        ("done", {}),
    ]
    [row] = model_requests()
    assert row.outcome == "completed"
    assert row.estimated is True


def test_nothing_is_recorded_when_the_provider_cannot_be_reached(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    model_requests: Callable[[], list[ModelRequest]],
) -> None:
    # Nothing listens on port 1, so the connection is refused.
    monkeypatch.setattr(settings, "LLM_BASE_URL", "http://127.0.0.1:1/v1")
    response = client.post(
        CHAT_URL, headers=superuser_token_headers, json={"messages": [owner("Hello")]}
    )

    assert without_usage(parse_sse(response.text)) == [
        ("error", {"kind": "provider_error"})
    ]
    assert model_requests() == []


def test_a_finished_reply_still_ends_with_done_when_recording_usage_fails(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    fake_provider: FakeProviderState,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def database_down(*_args: object) -> None:
        raise OperationalError("INSERT", {}, Exception("connection refused"))

    monkeypatch.setattr(usage, "record", database_down)
    fake_provider.scripts.append(Script(match="Hello", chunks=["Hi"]))
    caplog.set_level(logging.INFO)

    response = client.post(
        CHAT_URL, headers=superuser_token_headers, json={"messages": [owner("Hello")]}
    )

    assert without_usage(parse_sse(response.text)) == [
        ("delta", {"text": "Hi"}),
        ("done", {}),
    ]
    [record] = [
        r for r in caplog.records if r.name == "app.chat" and r.msg.startswith("chat")
    ]
    assert record.outcome == "completed"  # type: ignore[attr-defined]


def test_the_final_event_leaves_usage_out_when_the_database_cannot_give_it(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    fake_provider: FakeProviderState,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def database_down(*_args: object) -> None:
        raise OperationalError("SELECT", {}, Exception("connection refused"))

    monkeypatch.setattr(usage, "this_month", database_down)
    fake_provider.scripts.append(Script(match="Hello", chunks=["Hi"]))

    response = client.post(
        CHAT_URL, headers=superuser_token_headers, json={"messages": [owner("Hello")]}
    )

    assert parse_sse(response.text) == [("delta", {"text": "Hi"}), ("done", {})]
