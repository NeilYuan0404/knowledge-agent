from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, DateTime, ForeignKeyConstraint, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models import get_datetime_utc


class ResearchAccount(SQLModel, table=True):
    user_id: UUID = Field(primary_key=True, foreign_key="user.id", ondelete="CASCADE")
    invitation_digest: str | None = Field(default=None, unique=True, max_length=64)
    invitation_expires_at: datetime | None = Field(
        default=None, sa_type=DateTime(timezone=True)
    )


class ResearchSession(SQLModel, table=True):
    token_digest: str = Field(primary_key=True, max_length=64)
    user_id: UUID = Field(
        foreign_key="researchaccount.user_id", ondelete="CASCADE", index=True
    )
    expires_at: datetime = Field(sa_type=DateTime(timezone=True))


class ResearchAccountEvent(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(foreign_key="researchaccount.user_id", ondelete="CASCADE")
    operator: str = Field(max_length=255)
    action: str = Field(max_length=32)
    created_at: datetime = Field(
        default_factory=get_datetime_utc, sa_type=DateTime(timezone=True)
    )


class ResearchProject(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("owner_id", "request_id"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    owner_id: UUID = Field(foreign_key="researchaccount.user_id", ondelete="CASCADE")
    request_id: UUID
    title: str = Field(max_length=160)
    created_at: datetime = Field(
        default_factory=get_datetime_utc, sa_type=DateTime(timezone=True)
    )


class ResearchConversation(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("project_id", "id"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    project_id: UUID = Field(
        foreign_key="researchproject.id", ondelete="CASCADE", unique=True
    )


class ResearchMessage(SQLModel, table=True):
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "conversation_id"],
            ["researchconversation.project_id", "researchconversation.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("project_id", "conversation_id", "request_id"),
    )

    id: int | None = Field(default=None, primary_key=True, sa_type=BigInteger)
    project_id: UUID
    conversation_id: UUID
    request_id: UUID
    content: str
