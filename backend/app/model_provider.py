"""The model provider: one OpenAI-compatible chat-completions endpoint.

This is the only module that knows the provider speaks the OpenAI-compatible
chat-completions protocol. Which provider it is (Gemini in development) is
decided by configuration alone.
"""

from collections.abc import AsyncIterator, Sequence
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel

from app.core.config import settings
from app.models import Message, get_datetime_utc

_ROLES = {"owner": "user", "assistant": "assistant"}


class _Delta(BaseModel):
    content: str | None = None


class _Choice(BaseModel):
    delta: _Delta = _Delta()


class _Usage(BaseModel):
    total_tokens: int


class _Chunk(BaseModel):
    """One streamed chat-completions chunk: only the fields this module reads."""

    choices: list[_Choice] = []
    usage: _Usage | None = None


class ProviderError(Exception):
    """The provider could not produce a reply: unconfigured, failed or timed out.

    The message never includes Message content or provider response bodies.
    `error_class` names the underlying failure, for metadata-only logs.
    """

    def __init__(
        self,
        message: str,
        error_class: str,
        *,
        status: int | None = None,
        retry_after: datetime | None = None,
        tokens: int | None = None,
    ) -> None:
        super().__init__(message)
        self.error_class = error_class
        self.status = status
        self.retry_after = retry_after
        self.tokens = tokens


async def stream_reply(
    system_prompt: str, messages: Sequence[Message]
) -> AsyncIterator[str]:
    """Stream the assistant's reply to a Conversation, as text deltas."""
    prompt = [
        {"role": "system", "content": system_prompt},
        *({"role": _ROLES[m.author], "content": m.content} for m in messages),
    ]
    async for item in _stream_completion(prompt):
        if isinstance(item, str):
            yield item


class ResearchCompletion(BaseModel):
    text: str
    tokens: int | None


def research_provider_is_configured() -> bool:
    url = settings.LLM_BASE_URL
    if not (url and settings.LLM_CHAT_MODEL and settings.LLM_API_KEY):
        return False
    approved = (
        str(url).rstrip("/") == "https://api.groq.com/openai/v1"
        and settings.LLM_CHAT_MODEL == "openai/gpt-oss-20b"
    )
    controlled = (
        settings.FASTAPI_ENV == "development"
        and urlsplit(str(url)).hostname
        in {
            "127.0.0.1",
            "localhost",
            "::1",
            "fake-llm",
        }
        and settings.LLM_CHAT_MODEL == "fake-model"
    )
    return approved or controlled


def research_model_recipient() -> str | None:
    if not research_provider_is_configured():
        return None
    return f"{str(settings.LLM_BASE_URL).rstrip('/')} · {settings.LLM_CHAT_MODEL}"


async def complete_research_step(
    system_prompt: str, text: str, *, expected_recipient: str | None = None
) -> ResearchCompletion:
    recipient = research_model_recipient()
    if recipient is None or (expected_recipient and recipient != expected_recipient):
        raise ProviderError("approved provider is unavailable", "NotConfigured")

    prompt = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": text},
    ]
    tokens = None
    parts: list[str] = []
    size = 0
    async for item in _stream_completion(prompt, research=True):
        if isinstance(item, _Usage):
            tokens = item.total_tokens
        else:
            size += len(item)
            if size > 12000:
                raise ProviderError("provider reply exceeded size limit", "Oversize")
            parts.append(item)
    if not parts:
        raise ProviderError("provider returned no text", "EmptyReply", tokens=tokens)
    return ResearchCompletion(text="".join(parts), tokens=tokens)


def _retry_after(response: httpx.Response) -> datetime | None:
    value = response.headers.get("Retry-After")
    if value is None:
        return None
    try:
        if value.isdigit() and len(value) <= 9:
            return get_datetime_utc() + timedelta(seconds=int(value))
        parsed = parsedate_to_datetime(value)
        return parsed if parsed.tzinfo is not None else None
    except ValueError:
        return None


async def _stream_completion(
    prompt: list[dict[str, str]], *, research: bool = False
) -> AsyncIterator[str | _Usage]:
    if not (settings.LLM_BASE_URL and settings.LLM_API_KEY and settings.LLM_CHAT_MODEL):
        raise ProviderError("model provider is not configured", "NotConfigured")

    url = str(settings.LLM_BASE_URL).rstrip("/") + "/chat/completions"
    payload = {
        "model": settings.LLM_CHAT_MODEL,
        "stream": True,
        "messages": prompt,
    }
    if research:
        payload.update(
            max_completion_tokens=1600,
            stream_options={"include_usage": True},
        )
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
                        return
                    chunk = _Chunk.model_validate_json(data)
                    for choice in chunk.choices:
                        if choice.delta.content:
                            yield choice.delta.content
                    if research and chunk.usage is not None:
                        yield chunk.usage
                if research:
                    raise ProviderError("provider stream ended early", "Interrupted")
    except httpx.HTTPStatusError as error:
        raise ProviderError(
            f"provider answered {error.response.status_code}",
            type(error).__name__,
            status=error.response.status_code,
            retry_after=_retry_after(error.response),
        ) from None
    except httpx.HTTPError as error:
        raise ProviderError("provider request failed", type(error).__name__) from None
    except ValueError as error:
        # Say so without echoing the provider's data.
        raise ProviderError("malformed provider stream", type(error).__name__) from None
