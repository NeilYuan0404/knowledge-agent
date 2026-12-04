import logging
import time
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter
from fastapi.sse import EventSourceResponse, ServerSentEvent

from app import model_provider, usage
from app.api.deps import CurrentUser
from app.core.config import settings
from app.models import ChatRequest, Outcome

router = APIRouter(prefix="/chat", tags=["chat"])

# Metadata only (ADR 0002): never log Message content or provider responses.
logger = logging.getLogger("app.chat")

# Phase 1: no Library yet, so no claims about the owner's own work.
SYSTEM_PROMPT = """\
You are the owner's private assistant. Answer general questions normally, in \
the language the owner writes in (Chinese or English).

Make no claims about the owner's own experience or past work: what they have \
built, used, or written. If asked about it, explain that the owner's Articles \
are not connected yet, so you have no evidence about their own experience, and \
offer to help with the general topic instead."""


@router.post("/", response_class=EventSourceResponse)
async def chat(
    _user: CurrentUser, conversation: ChatRequest
) -> AsyncIterator[ServerSentEvent]:
    """Stream the assistant's reply to a Conversation as server-sent events.

    Events: `delta` ({text}) for each piece of the reply, then either `done`
    ({usage}) or `error` ({kind, usage}), where `usage` is this month's usage
    with the reply's included. A request that reached the provider is recorded,
    even if the browser disconnects first.
    """
    started = time.monotonic()
    reply = model_provider.Reply(SYSTEM_PROMPT, conversation.messages)
    # Stays "stopped" if the browser disconnects before the reply ends.
    outcome: Outcome = "stopped"
    error_class: str | None = None
    recorded = False

    def record() -> dict[str, Any]:
        nonlocal recorded
        recorded = True
        if reply.sent:
            usage.record(reply.model, reply.usage, outcome)
        return usage.this_month().model_dump(mode="json")

    try:
        async for text in reply.text():
            yield ServerSentEvent(event="delta", data={"text": text})
    except model_provider.ProviderError as error:
        outcome, error_class = "provider_error", error.error_class
        yield ServerSentEvent(
            event="error", data={"kind": "provider_error", "usage": record()}
        )
    else:
        outcome = "completed"
        yield ServerSentEvent(event="done", data={"usage": record()})
    finally:
        if not recorded and reply.sent:
            usage.record(reply.model, reply.usage, outcome)
        logger.info(
            "chat request %s",
            outcome,
            extra={
                "model": settings.LLM_CHAT_MODEL,
                "outcome": outcome,
                "error_class": error_class,
                "message_count": len(conversation.messages),
                "input_tokens": reply.usage.input_tokens,
                "output_tokens": reply.usage.output_tokens,
                "estimated": reply.usage.estimated,
                "duration_ms": round((time.monotonic() - started) * 1000),
            },
        )
