"""Token usage: one recorded row per model request, summed per calendar month.

Metadata only (ADR 0002): nothing here sees Message content.
"""

from datetime import UTC, datetime

from sqlmodel import Session, col, func, select

from app.core.db import engine
from app.model_provider import Usage
from app.models import ModelRequest, Outcome, UsagePublic


def record(model: str, usage: Usage, outcome: Outcome) -> None:
    """Record one model request."""
    with Session(engine) as session:
        session.add(
            ModelRequest(
                model=model,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                estimated=usage.estimated,
                outcome=outcome,
            )
        )
        session.commit()


def this_month(now: datetime | None = None) -> UsagePublic:
    """Tokens used in the calendar month (UTC) containing `now`."""
    now = (now or datetime.now(UTC)).astimezone(UTC)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end = (
        start.replace(year=start.year + 1, month=1)
        if start.month == 12
        else start.replace(month=start.month + 1)
    )
    statement = select(
        func.coalesce(
            func.sum(ModelRequest.input_tokens + ModelRequest.output_tokens), 0
        ),
        func.coalesce(func.bool_or(ModelRequest.estimated), False),
    ).where(col(ModelRequest.created_at) >= start, col(ModelRequest.created_at) < end)
    with Session(engine) as session:
        tokens, approximate = session.exec(statement).one()
    return UsagePublic(
        period_start=start,
        period_end=end,
        tokens_used=tokens,
        approximate=approximate,
    )
