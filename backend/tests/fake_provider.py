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
  ``malformed`` to stream data that is not valid JSON.
  Matching on content keeps scripts independent across parallel tests.
- ``GET /_fake/requests`` lists the requests received, so tests can assert on
  what the provider was sent (for example, the system prompt).
- ``POST /_fake/reset`` forgets scripts and received requests.
"""

import argparse
import asyncio
import json
import threading
from collections.abc import AsyncIterator
from typing import Any

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel


class Usage(BaseModel):
    prompt_tokens: int
    completion_tokens: int


class Script(BaseModel):
    match: str
    chunks: list[str] = ["Scripted ", "reply."]
    usage: Usage | None = Usage(prompt_tokens=10, completion_tokens=5)
    delay_seconds: float = 0
    fail_status: int | None = None
    malformed: bool = False


class FakeProviderState:
    def __init__(self) -> None:
        self.scripts: list[Script] = []
        self.requests: list[dict[str, Any]] = []
        self.lock = threading.Lock()

    def reset(self) -> None:
        with self.lock:
            self.scripts.clear()
            self.requests.clear()

    def script_for(self, last_content: str) -> Script | None:
        with self.lock:
            for script in reversed(self.scripts):
                if script.match in last_content:
                    return script
        return None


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

    @app.post("/v1/chat/completions")
    async def chat_completions(request: Request) -> Any:
        body = await request.json()
        with state.lock:
            state.requests.append(
                {
                    "headers": {"authorization": request.headers.get("authorization")},
                    "body": body,
                }
            )
        last_content = body["messages"][-1]["content"]
        script = state.script_for(last_content) or _default_script(last_content)

        if script.fail_status is not None:
            return JSONResponse(
                {"error": {"message": "scripted failure"}},
                status_code=script.fail_status,
            )

        include_usage = body.get("stream_options", {}).get("include_usage", False)

        async def stream() -> AsyncIterator[str]:
            if script.malformed:
                yield "data: {not json\n\n"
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


class FakeProviderServer:
    """Runs the fake provider in a background thread, for pytest."""

    def __init__(self, port: int = 0) -> None:
        self.state = FakeProviderState()
        config = uvicorn.Config(
            create_app(self.state), host="127.0.0.1", port=port, log_level="warning"
        )
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, daemon=True)

    @property
    def base_url(self) -> str:
        sockets = self._server.servers[0].sockets
        port = sockets[0].getsockname()[1]
        return f"http://127.0.0.1:{port}/v1"

    def start(self) -> None:
        self._thread.start()
        while not self._server.started:
            threading.Event().wait(0.01)

    def stop(self) -> None:
        self._server.should_exit = True
        self._thread.join()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    uvicorn.run(create_app(), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
