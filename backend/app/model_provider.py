"""The model provider: one OpenAI-compatible chat-completions endpoint.

This is the only module that knows the provider speaks the OpenAI-compatible
chat-completions protocol. Which provider it is (Gemini in development) is
decided by configuration alone.
"""

import math
from collections.abc import AsyncIterator, Sequence

import httpx
from pydantic import BaseModel

from app.core.config import settings
from app.models import Message

_ROLES = {"owner": "user", "assistant": "assistant"}


class _Delta(BaseModel):
    content: str | None = None


class _Choice(BaseModel):
    delta: _Delta = _Delta()


class _Usage(BaseModel):
    # Optional, so a malformed usage report never fails the reply's text.
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


class _Chunk(BaseModel):
    """One streamed chat-completions chunk: only the fields this module reads."""

    choices: list[_Choice] = []
    usage: _Usage | None = None


class Usage(BaseModel):
    """The tokens a model request used, as the provider reported or estimated."""

    input_tokens: int
    output_tokens: int
    # The provider reported no usage, so these figures are estimates.
    estimated: bool


class ProviderError(Exception):
    """The provider could not produce a reply: unconfigured, failed or timed out.

    The message never includes Message content or provider response bodies.
    `error_class` names the underlying failure, for metadata-only logs.
    """

    def __init__(self, message: str, error_class: str) -> None:
        super().__init__(message)
        self.error_class = error_class


def estimate_tokens(text: str) -> int:
    """A rough token count: about 4 characters per token for ASCII, such as
    English, and one per other character, such as Chinese."""
    ascii_chars = sum(char.isascii() for char in text)
    return math.ceil(ascii_chars / 4) + len(text) - ascii_chars


class Reply:
    """The assistant's reply to a Conversation, streamed from the provider.

    `model` is the configured chat model it asks for. Iterate `text()` once to
    stream it. `usage` is what the request has used so
    far, readable at any point, including after a failure or after the caller
    stopped reading.
    """

    def __init__(self, system_prompt: str, messages: Sequence[Message]) -> None:
        self._messages = [
            {"role": "system", "content": system_prompt},
            *({"role": _ROLES[m.author], "content": m.content} for m in messages),
        ]
        self.model = settings.LLM_CHAT_MODEL or ""
        # A request went out to the provider (it may still have failed). False
        # again if no connection could be made, so the provider never saw it.
        self.sent = False
        # The provider took the request, so it counts its input tokens.
        self._accepted = False
        self._reported: Usage | None = None
        self._received: list[str] = []

    @property
    def usage(self) -> Usage:
        """The provider's own figures if it reported them; otherwise an
        estimate once the provider took the request, and none before."""
        if self._reported:
            return self._reported
        if not self._accepted:
            return Usage(input_tokens=0, output_tokens=0, estimated=False)
        return Usage(
            input_tokens=sum(estimate_tokens(m["content"]) for m in self._messages),
            output_tokens=estimate_tokens("".join(self._received)),
            estimated=True,
        )

    async def text(self) -> AsyncIterator[str]:
        """Stream the reply as text deltas. Raises `ProviderError`."""
        if not (settings.LLM_BASE_URL and settings.LLM_API_KEY and self.model):
            raise ProviderError("model provider is not configured", "NotConfigured")

        url = str(settings.LLM_BASE_URL).rstrip("/") + "/chat/completions"
        payload = {
            "model": self.model,
            "stream": True,
            # Without this, OpenAI-compatible providers report no usage.
            "stream_options": {"include_usage": True},
            "messages": self._messages,
        }
        headers = {"Authorization": f"Bearer {settings.LLM_API_KEY}"}

        self.sent = True
        try:
            async with httpx.AsyncClient(
                timeout=settings.LLM_TIMEOUT_SECONDS
            ) as client:
                async with client.stream(
                    "POST", url, json=payload, headers=headers
                ) as response:
                    response.raise_for_status()
                    self._accepted = True
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line.removeprefix("data:").strip()
                        if data == "[DONE]":
                            break
                        chunk = _Chunk.model_validate_json(data)
                        if chunk.usage:
                            self._reported = _usage(chunk.usage) or self._reported
                        for choice in chunk.choices:
                            if choice.delta.content:
                                self._received.append(choice.delta.content)
                                yield choice.delta.content
        except (httpx.ConnectError, httpx.ConnectTimeout) as error:
            # The request never reached the provider.
            self.sent = False
            raise ProviderError(
                "provider request failed", type(error).__name__
            ) from None
        except httpx.HTTPStatusError as error:
            raise ProviderError(
                f"provider answered {error.response.status_code}",
                type(error).__name__,
            ) from None
        except httpx.HTTPError as error:
            raise ProviderError(
                "provider request failed", type(error).__name__
            ) from None
        except ValueError as error:
            # Not JSON, or not a chunk's shape (pydantic's ValidationError is a
            # ValueError): say so without echoing the provider's data.
            raise ProviderError(
                "malformed provider stream", type(error).__name__
            ) from None


def _usage(reported: _Usage) -> Usage | None:
    """The reported usage, or None if it lacks a count (then it is estimated)."""
    if reported.prompt_tokens is None or reported.completion_tokens is None:
        return None
    # Gemini leaves thinking tokens out of completion_tokens but bills them as
    # output; they show only in total_tokens.
    output = reported.completion_tokens
    if reported.total_tokens is not None:
        output = max(output, reported.total_tokens - reported.prompt_tokens)
    return Usage(
        input_tokens=reported.prompt_tokens, output_tokens=output, estimated=False
    )
