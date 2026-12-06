from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from pydantic import JsonValue
from sqlalchemy import (
    JSON,
    BigInteger,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    text,
)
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
    memory_version: int = Field(
        default=0, sa_column_kwargs={"server_default": text("0")}
    )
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
        UniqueConstraint("project_id", "id", name="uq_researchmessage_project_id"),
        UniqueConstraint(
            "project_id",
            "conversation_id",
            "id",
            name="uq_researchmessage_memory_origin",
        ),
    )

    id: int | None = Field(default=None, primary_key=True, sa_type=BigInteger)
    project_id: UUID
    conversation_id: UUID
    request_id: UUID
    content: str
    author: str = Field(default="researcher", max_length=12)


class ResearchObjective(SQLModel, table=True):
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "conversation_id"],
            ["researchconversation.project_id", "researchconversation.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["project_id", "previous_id"],
            ["researchobjective.project_id", "researchobjective.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("project_id", "id"),
        UniqueConstraint("project_id", "request_id"),
        UniqueConstraint("project_id", "previous_id"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    project_id: UUID
    conversation_id: UUID
    request_id: UUID
    previous_id: UUID | None = None
    kind: str = Field(max_length=40)
    content: str
    options: dict[str, JsonValue] = Field(sa_type=JSON)
    follow_up: str | None = None
    status: str = Field(max_length=32)
    results: dict[str, JsonValue] = Field(default_factory=dict, sa_type=JSON)
    events: list[dict[str, JsonValue]] = Field(default_factory=list, sa_type=JSON)
    failure: str | None = Field(default=None, max_length=40)
    retry_after: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    created_at: datetime = Field(
        default_factory=get_datetime_utc, sa_type=DateTime(timezone=True)
    )
    deadline: datetime = Field(sa_type=DateTime(timezone=True))


class ResearchModelAttempt(SQLModel, table=True):
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "objective_id"],
            ["researchobjective.project_id", "researchobjective.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("objective_id", "step"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    project_id: UUID
    objective_id: UUID
    researcher_id: UUID = Field(
        foreign_key="researchaccount.user_id", ondelete="CASCADE", index=True
    )
    step: str = Field(max_length=40)
    created_at: datetime = Field(
        default_factory=get_datetime_utc, sa_type=DateTime(timezone=True)
    )
    deadline: datetime = Field(sa_type=DateTime(timezone=True))
    finished_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    tokens: int
    material_recipient: str | None = Field(default=None, max_length=320)


class ResearchMaterial(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("project_id", "id"),
        UniqueConstraint("project_id", "request_id"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    project_id: UUID = Field(
        foreign_key="researchproject.id", ondelete="CASCADE", index=True
    )
    request_id: UUID
    filename: str = Field(max_length=240)
    format: str = Field(max_length=12)
    kind: str = Field(max_length=24)
    checksum: str = Field(max_length=64)
    size: int
    status: str = Field(max_length=12)
    limitation: str | None = None
    excerpts: list[dict[str, JsonValue]] = Field(sa_type=JSON)
    created_at: datetime = Field(
        default_factory=get_datetime_utc, sa_type=DateTime(timezone=True)
    )


class ResearchMaterialGrant(SQLModel, table=True):
    __table_args__ = (
        ForeignKeyConstraint(
            ["origin_project_id", "material_id"],
            ["researchmaterial.project_id", "researchmaterial.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("destination_project_id", "request_id"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    destination_project_id: UUID = Field(
        foreign_key="researchproject.id", ondelete="CASCADE", index=True
    )
    request_id: UUID
    origin_project_id: UUID
    material_id: UUID
    locators: list[str] = Field(sa_type=JSON)
    recipient: str = Field(max_length=320)
    authorized_by: UUID = Field(
        foreign_key="researchaccount.user_id", ondelete="CASCADE"
    )
    authorized_at: datetime = Field(
        default_factory=get_datetime_utc, sa_type=DateTime(timezone=True)
    )
    revoked_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))


class ResearchModelMaterialExcerpt(SQLModel, table=True):
    attempt_id: UUID = Field(
        foreign_key="researchmodelattempt.id", ondelete="CASCADE", primary_key=True
    )
    position: int = Field(primary_key=True)
    # Stable origin references survive eventual deletion of the original or grant.
    origin_project_id: UUID
    material_id: UUID
    locator: str = Field(max_length=80)
    grant_id: UUID = Field(index=True)


class ResearchLiteratureSearch(SQLModel, table=True):
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "objective_id"],
            ["researchobjective.project_id", "researchobjective.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["project_id", "message_id"],
            ["researchmessage.project_id", "researchmessage.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("project_id", "id"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    project_id: UUID
    objective_id: UUID = Field(unique=True)
    message_id: int = Field(sa_type=BigInteger, unique=True)
    searched_at: datetime = Field(sa_type=DateTime(timezone=True))
    receipt: dict[str, JsonValue] = Field(sa_type=JSON)


class ResearchLiteratureSource(SQLModel, table=True):
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "search_id"],
            ["researchliteraturesearch.project_id", "researchliteraturesearch.id"],
            ondelete="CASCADE",
        ),
        Index("ix_researchliteraturesource_project_search", "project_id", "search_id"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    project_id: UUID
    search_id: UUID
    position: int
    record: dict[str, JsonValue] = Field(sa_type=JSON)


class ResearchMemoryConfirmation(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("project_id", "id"),
        UniqueConstraint("project_id", "request_id"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    project_id: UUID = Field(foreign_key="researchproject.id", ondelete="CASCADE")
    request_id: UUID
    researcher_id: UUID = Field(
        foreign_key="researchaccount.user_id", ondelete="CASCADE"
    )
    version: int
    confirmed_at: datetime = Field(
        default_factory=get_datetime_utc, sa_type=DateTime(timezone=True)
    )


MemoryKind = Literal[
    "decision", "key_parameter", "protocol_change", "task_completion", "open_question"
]


class ResearchMemoryProposal(SQLModel, table=True):
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "conversation_id", "message_id"],
            [
                "researchmessage.project_id",
                "researchmessage.conversation_id",
                "researchmessage.id",
            ],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["project_id", "confirmation_id"],
            ["researchmemoryconfirmation.project_id", "researchmemoryconfirmation.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("project_id", "request_id"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    project_id: UUID
    request_id: UUID
    conversation_id: UUID
    message_id: int = Field(sa_type=BigInteger)
    kind: MemoryKind = Field(sa_type=String(32))
    statement: str
    rationale: str | None = None
    sources: list[dict[str, str | None]] = Field(default_factory=list, sa_type=JSON)
    confirmation_id: UUID | None = None
    created_at: datetime = Field(
        default_factory=get_datetime_utc, sa_type=DateTime(timezone=True)
    )


OutputKind = Literal["protocol", "analysis_plan", "r_script"]
OutputRevisionKind = Literal["researcher", "proposal", "applied", "restored"]


class ResearchOutput(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("project_id", "request_id"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    project_id: UUID = Field(
        foreign_key="researchproject.id", ondelete="CASCADE", index=True
    )
    request_id: UUID
    kind: OutputKind = Field(sa_type=String(24))
    title: str = Field(max_length=160)
    language: str = Field(max_length=80)
    created_at: datetime = Field(
        default_factory=get_datetime_utc, sa_type=DateTime(timezone=True)
    )


class ResearchOutputRevision(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("output_id", "request_id"),
        UniqueConstraint("output_id", "number"),
        UniqueConstraint("output_id", "review_request_id"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    output_id: UUID = Field(foreign_key="researchoutput.id", ondelete="CASCADE")
    number: int
    request_id: UUID
    kind: OutputRevisionKind = Field(sa_type=String(16))
    base_id: UUID | None = None
    source_revision_id: UUID | None = None
    content: str
    citations: list[dict[str, JsonValue]] = Field(default_factory=list, sa_type=JSON)
    created_at: datetime = Field(
        default_factory=get_datetime_utc, sa_type=DateTime(timezone=True)
    )
    review_request_id: UUID | None = None
    reviewed_by: UUID | None = None
    reviewed_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
