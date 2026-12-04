import uuid
from datetime import UTC, datetime
from typing import Literal

from pydantic import EmailStr, field_validator
from sqlalchemy import DateTime
from sqlmodel import Field, SQLModel


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


# Shared properties
class UserBase(SQLModel):
    email: EmailStr = Field(unique=True, index=True, max_length=255)
    is_active: bool = True
    is_superuser: bool = False
    full_name: str | None = Field(default=None, max_length=255)


# Properties to receive via API on creation
class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=128)


class UserUpdate(SQLModel):
    email: EmailStr | None = Field(default=None, max_length=255)
    is_active: bool | None = None
    is_superuser: bool | None = None
    full_name: str | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserUpdateMe(SQLModel):
    full_name: str | None = Field(default=None, max_length=255)
    email: EmailStr | None = Field(default=None, max_length=255)


class UpdatePassword(SQLModel):
    current_password: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


# Database model, database table inferred from class name
class User(UserBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    hashed_password: str
    created_at: datetime | None = Field(default_factory=get_datetime_utc)


# Properties to return via API, id is always required
class UserPublic(UserBase):
    id: uuid.UUID
    created_at: datetime | None = None


class StatusMessage(SQLModel):
    """A plain status reply, e.g. "Password updated". Not a Conversation Message."""

    message: str


# JSON payload containing access token
class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"


# Contents of JWT token
class TokenPayload(SQLModel):
    sub: str | None = None


# Chat: the browser sends a Conversation's Messages; the server keeps none.
class Message(SQLModel):
    author: Literal["owner", "assistant"]
    content: str


class ChatRequest(SQLModel):
    messages: list[Message]

    @field_validator("messages")
    @classmethod
    def _last_message_is_from_owner(cls, messages: list[Message]) -> list[Message]:
        if not messages or messages[-1].author != "owner":
            raise ValueError("A Conversation must end with a Message from the owner")
        return messages


# Usage: one row per model request. Metadata only (ADR 0002): no Message content.
Outcome = Literal["completed", "stopped", "provider_error", "refused"]


class ModelRequest(SQLModel, table=True):
    __tablename__ = "model_request"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),
        index=True,
    )
    model: str = Field(max_length=255)
    input_tokens: int
    output_tokens: int
    # The provider reported no usage, so the server estimated it.
    estimated: bool
    outcome: str = Field(max_length=32)


class UsagePublic(SQLModel):
    """Token usage in the current calendar month (UTC)."""

    period_start: datetime
    period_end: datetime
    tokens_used: int
    # Some of the figures are the server's estimates, not the provider's.
    approximate: bool
