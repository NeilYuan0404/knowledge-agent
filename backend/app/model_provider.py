"""The model provider: one OpenAI-compatible chat-completions endpoint.

This is the only module that knows the provider speaks the OpenAI-compatible
chat-completions protocol. Which provider it is (Gemini in development) is
decided by configuration alone.
"""

import json
from collections.abc import AsyncIterator, Sequence

import httpx

from app.core.config import settings
from app.models import MessageIn

_ROLES = {"owner": "user", "assistant": "assistant"}


class ProviderError(Exception):
    """The provider could not produce a reply: unconfigured, failed or timed out.

    The message never includes Message content or provider response bodies.
    """


async def stream_reply(
    system_prompt: str, messages: Sequence[MessageIn]
) -> AsyncIterator[str]:
    """Stream the assistant's reply to a Conversation, as text deltas."""
    if not (settings.LLM_BASE_URL and settings.LLM_API_KEY and settings.LLM_CHAT_MODEL):
        raise ProviderError("model provider is not configured")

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
                    chunk = json.loads(data)
                    for choice in chunk.get("choices", []):
                        text = choice.get("delta", {}).get("content")
                        if text:
                            yield text
    except httpx.HTTPStatusError as error:
        raise ProviderError(f"provider answered {error.response.status_code}") from None
    except httpx.HTTPError as error:
        raise ProviderError(type(error).__name__) from None
    except ValueError:
        # Not valid JSON: say so without echoing the provider's data.
        raise ProviderError("malformed provider stream") from None
