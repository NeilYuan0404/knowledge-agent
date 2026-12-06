import logging
import time
from collections.abc import AsyncIterator, Callable
from typing import Any

import anyio
import anyio.to_thread
from fastapi import APIRouter
from fastapi.sse import EventSourceResponse, ServerSentEvent
from sqlalchemy.exc import SQLAlchemyError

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


async def _off_loop[T](function: Callable[[], T]) -> T:
    """Run blocking database work in a thread, so other requests keep going.

    Shielded: a request recorded as the browser disconnects is still recorded.
    """
    with anyio.CancelScope(shield=True):
        result = await anyio.to_thread.run_sync(function)
    return result


def _record(reply: model_provider.Reply, outcome: Outcome) -> None:
    """Record a request that reached the provider. A database failure is
    logged, not raised: the reply has already been streamed."""
    if not reply.sent:
        return
    try:
        usage.record(reply.model, reply.usage, outcome)
    except SQLAlchemyError:
        logger.exception("could not record usage")


def _this_month() -> dict[str, Any] | None:
    """This month's usage for a final event, or None if the database failed."""
    try:
        return usage.this_month().model_dump(mode="json")
    except SQLAlchemyError:
        logger.exception("could not read this month's usage")
        return None


@router.post("/", response_class=EventSourceResponse)
async def chat(
    _user: CurrentUser, conversation: ChatRequest
) -> AsyncIterator[ServerSentEvent]:
    """Stream the assistant's reply to a Conversation as server-sent events.

    Events: `delta` ({text}) for each piece of the reply, then either `done`
    ({usage}) or `error` ({kind, usage}), where `usage` is this month's usage
    with the reply's included, left out if the database could not give it. A
    request that reached the provider is recorded, even if the browser
    disconnects first.
    """
    started = time.monotonic()
    reply = model_provider.Reply(SYSTEM_PROMPT, conversation.messages)
    # Stays "stopped" if the browser disconnects before the reply ends.
    outcome: Outcome = "stopped"
    error_class: str | None = None
    recorded = False

    async def record() -> dict[str, Any]:
        """Record the request; return the final event's usage field, if any."""
        nonlocal recorded
        recorded = True
        await _off_loop(lambda: _record(reply, outcome))
        month = await _off_loop(_this_month)
        return {"usage": month} if month else {}

    try:
        async for text in reply.text():
            yield ServerSentEvent(event="delta", data={"text": text})
    except model_provider.ProviderError as error:
        outcome, error_class = "provider_error", error.error_class
        yield ServerSentEvent(
            event="error", data={"kind": "provider_error", **await record()}
        )
    else:
        outcome = "completed"
        yield ServerSentEvent(event="done", data=await record())
    finally:
        if not recorded:
            await _off_loop(lambda: _record(reply, outcome))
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
