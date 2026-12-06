"""A fake OpenAI-compatible model provider for tests.

The app reaches it purely through ``LLM_BASE_URL``, so no app code knows it is
under test, and no test calls a real, paid API. pytest runs it in a thread (see
``tests/conftest.py``); Playwright runs it as its own server:

    uv run python -m tests.fake_provider --port 8765

Behaviour:

- ``POST /v1/chat/completions`` streams a reply in the chat-completions SSE
  format. By default the reply is ``You said: <last message>`` in two chunks,
  with token usage reported in a final chunk.
- ``POST /_fake/scripts`` registers a scripted reply, chosen when the last
  Message of a request contains ``match``. A script sets the reply ``chunks``,
  the ``usage`` reported (``null`` for none), a ``delay_seconds`` between
  chunks, a ``fail_status`` to answer with an HTTP error instead, or
  ``raw_data`` to stream these SSE data payloads verbatim (for malformed or
  unexpected streams). With ``fail_times``, only the first that many matching
  requests fail; later ones get the scripted reply (for testing Retry).
  Matching on content keeps scripts independent across parallel tests.
- ``GET /_fake/requests`` lists the requests received, so tests can assert on
  what the provider was sent (for example, the system prompt).
- ``POST /_fake/reset`` forgets scripts and received requests.
"""

import argparse
import asyncio
import json
import threading
from collections.abc import AsyncIterator, Callable
from typing import Any

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

from tests.fake_literature import literature_router
from tests.utils.server import BackgroundServer


class Usage(BaseModel):
    prompt_tokens: int
    completion_tokens: int


class Script(BaseModel):
    match: str
    chunks: list[str] = ["Scripted ", "reply."]
    usage: Usage | None = Usage(prompt_tokens=10, completion_tokens=5)
    delay_seconds: float = 0
    fail_status: int | None = None
    fail_times: int | None = None
    raw_data: list[str] | None = None


class FakeProviderState:
    def __init__(self) -> None:
        self.scripts: list[Script] = []
        self.requests: list[dict[str, Any]] = []
        self.on_request: Callable[[], None] | None = None
        # How many times each script (by id()) has failed a request.
        self.failures: dict[int, int] = {}
        self.lock = threading.Lock()

    def reset(self) -> None:
        with self.lock:
            self.scripts.clear()
            self.requests.clear()
            self.on_request = None
            self.failures.clear()

    def script_for(self, last_content: str) -> Script | None:
        with self.lock:
            for script in reversed(self.scripts):
                if script.match in last_content:
                    return script
        return None

    def should_fail(self, script: Script) -> bool:
        """Whether a request ``script`` fails, counting it against ``fail_times``."""
        if script.fail_times is None:
            return True
        with self.lock:
            key = id(script)
            failed = self.failures.get(key, 0)
            if failed >= script.fail_times:
                return False
            self.failures[key] = failed + 1
            return True


def _default_script(last_content: str) -> Script:
    return Script(match="", chunks=["You said: ", last_content])


def _chunk(content: str | None, *, finish: bool = False) -> dict[str, Any]:
    delta = {} if content is None else {"content": content}
    return {
        "object": "chat.completion.chunk",
        "choices": [
            {"index": 0, "delta": delta, "finish_reason": "stop" if finish else None}
        ],
    }


def create_app(state: FakeProviderState | None = None) -> FastAPI:
    state = state or FakeProviderState()
    app = FastAPI()
    app.state.fake = state
    app.include_router(literature_router())

    @app.post("/v1/chat/completions")
    async def chat_completions(request: Request) -> Any:
        body = await request.json()
        if state.on_request is not None:
            await asyncio.to_thread(state.on_request)
        with state.lock:
            state.requests.append(
                {
                    "headers": {"authorization": request.headers.get("authorization")},
                    "body": body,
                }
            )
        last_content = body["messages"][-1]["content"]
        script = state.script_for(last_content) or _default_script(last_content)

        if script.fail_status is not None and state.should_fail(script):
            return JSONResponse(
                {"error": {"message": "scripted failure"}},
                status_code=script.fail_status,
            )

        include_usage = body.get("stream_options", {}).get("include_usage", False)

        async def stream() -> AsyncIterator[str]:
            if script.raw_data is not None:
                for data in script.raw_data:
                    yield f"data: {data}\n\n"
                return
            for index, text in enumerate(script.chunks):
                if index and script.delay_seconds:
                    await asyncio.sleep(script.delay_seconds)
                yield f"data: {json.dumps(_chunk(text))}\n\n"
            yield f"data: {json.dumps(_chunk(None, finish=True))}\n\n"
            if include_usage and script.usage is not None:
                usage_chunk = {
                    "object": "chat.completion.chunk",
                    "choices": [],
                    "usage": {
                        **script.usage.model_dump(),
                        "total_tokens": script.usage.prompt_tokens
                        + script.usage.completion_tokens,
                    },
                }
                yield f"data: {json.dumps(usage_chunk)}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(stream(), media_type="text/event-stream")

    @app.post("/_fake/scripts")
    def add_script(script: Script) -> Script:
        with state.lock:
            state.scripts.append(script)
        return script

    @app.get("/_fake/requests")
    def list_requests() -> list[dict[str, Any]]:
        with state.lock:
            return list(state.requests)

    @app.post("/_fake/reset")
    def reset() -> None:
        state.reset()

    return app


class FakeProviderServer(BackgroundServer):
    """Runs the fake provider in a background thread, for pytest."""

    def __init__(self) -> None:
        self.state = FakeProviderState()
        super().__init__(create_app(self.state))

    @property
    def base_url(self) -> str:
        return f"{self.url}/v1"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    uvicorn.run(create_app(), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
