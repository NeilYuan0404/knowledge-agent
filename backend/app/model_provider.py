"""The model provider: one OpenAI-compatible chat-completions endpoint.

This is the only module that knows the provider speaks the OpenAI-compatible
chat-completions protocol. Which provider it is (Gemini in development) is
decided by configuration alone.
"""

from collections.abc import AsyncIterator, Sequence

import httpx
from pydantic import BaseModel

from app.core.config import settings
from app.models import MessageIn

_ROLES = {"owner": "user", "assistant": "assistant"}


class _Delta(BaseModel):
    content: str | None = None


class _Choice(BaseModel):
    delta: _Delta = _Delta()


class _Chunk(BaseModel):
    """One streamed chat-completions chunk: only the fields this module reads."""

    choices: list[_Choice] = []


class ProviderError(Exception):
    """The provider could not produce a reply: unconfigured, failed or timed out.

    The message never includes Message content or provider response bodies.
    `error_class` names the underlying failure, for metadata-only logs.
    """

    def __init__(self, message: str, error_class: str) -> None:
        super().__init__(message)
        self.error_class = error_class


async def stream_reply(
    system_prompt: str, messages: Sequence[MessageIn]
) -> AsyncIterator[str]:
    """Stream the assistant's reply to a Conversation, as text deltas."""
    if not (settings.LLM_BASE_URL and settings.LLM_API_KEY and settings.LLM_CHAT_MODEL):
        raise ProviderError("model provider is not configured", "NotConfigured")

    url = str(settings.LLM_BASE_URL).rstrip("/") + "/chat/completions"
    payload = {
        "model": settings.LLM_CHAT_MODEL,
        "stream": True,
        "messages": [
            {"role": "system", "content": system_prompt},
            *({"role": _ROLES[m.author], "content": m.content} for m in messages),
        ],
    }
    headers = {"Authorization": f"Bearer {settings.LLM_API_KEY}"}

    try:
        async with httpx.AsyncClient(timeout=settings.LLM_TIMEOUT_SECONDS) as client:
            async with client.stream(
                "POST", url, json=payload, headers=headers
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line.removeprefix("data:").strip()
                    if data == "[DONE]":
                        break
                    for choice in _Chunk.model_validate_json(data).choices:
                        if choice.delta.content:
                            yield choice.delta.content
    except httpx.HTTPStatusError as error:
        raise ProviderError(
            f"provider answered {error.response.status_code}", type(error).__name__
        ) from None
    except httpx.HTTPError as error:
        raise ProviderError("provider request failed", type(error).__name__) from None
    except ValueError as error:
        # Not JSON, or not a chunk's shape (pydantic's ValidationError is a
        # ValueError): say so without echoing the provider's data.
        raise ProviderError("malformed provider stream", type(error).__name__) from None
