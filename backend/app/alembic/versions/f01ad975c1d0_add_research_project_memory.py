"""Add Research OS Project Memory and review records

Revision ID: f01ad975c1d0
Revises: db542490dc1a
"""

import sqlalchemy as sa
from alembic import op

revision = "f01ad975c1d0"
down_revision = "db542490dc1a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "researchproject",
        sa.Column("memory_version", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_unique_constraint(
        "uq_researchmessage_memory_origin",
        "researchmessage",
        ["project_id", "conversation_id", "id"],
    )
    op.create_table(
        "researchmemoryconfirmation",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("researcher_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"], ["researchproject.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["researcher_id"], ["researchaccount.user_id"], ondelete="CASCADE"
        ),
        sa.UniqueConstraint("project_id", "id"),
        sa.UniqueConstraint("project_id", "request_id"),
    )
    op.create_table(
        "researchmemoryproposal",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("message_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("statement", sa.String(), nullable=False),
        sa.Column("rationale", sa.String()),
        sa.Column("sources", sa.JSON(), nullable=False),
        sa.Column("confirmation_id", sa.Uuid()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id", "conversation_id", "message_id"],
            [
                "researchmessage.project_id",
                "researchmessage.conversation_id",
                "researchmessage.id",
            ],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "confirmation_id"],
            ["researchmemoryconfirmation.project_id", "researchmemoryconfirmation.id"],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("project_id", "request_id"),
    )


def downgrade() -> None:
    op.drop_table("researchmemoryproposal")
    op.drop_table("researchmemoryconfirmation")
    op.drop_constraint(
        "uq_researchmessage_memory_origin", "researchmessage", type_="unique"
    )
    op.drop_column("researchproject", "memory_version")
