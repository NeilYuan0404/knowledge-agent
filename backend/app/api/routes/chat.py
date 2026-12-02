import logging
import time
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.sse import EventSourceResponse, ServerSentEvent

from app import model_provider
from app.api.deps import CurrentUser
from app.core.config import settings
from app.models import ConversationIn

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
    _user: CurrentUser, conversation: ConversationIn
) -> AsyncIterator[ServerSentEvent]:
    """Stream the assistant's reply to a Conversation as server-sent events.

    Events: `delta` ({text}) for each piece of the reply, then either `done`
    or `error` ({kind}).
    """
    started = time.monotonic()
    # Stays "stopped" if the browser disconnects before the reply ends.
    outcome, error_class = "stopped", None
    try:
        async for text in model_provider.stream_reply(
            SYSTEM_PROMPT, conversation.messages
        ):
            yield ServerSentEvent(event="delta", data={"text": text})
    except model_provider.ProviderError as error:
        outcome, error_class = "provider_error", error.error_class
        yield ServerSentEvent(event="error", data={"kind": "provider_error"})
    else:
        outcome = "completed"
        yield ServerSentEvent(event="done", data={})
    finally:
        logger.info(
            "chat request %s",
            outcome,
            extra={
                "model": settings.LLM_CHAT_MODEL,
                "outcome": outcome,
                "error_class": error_class,
                "message_count": len(conversation.messages),
                "duration_ms": round((time.monotonic() - started) * 1000),
            },
        )
