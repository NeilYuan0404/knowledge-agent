"""Add private Research OS workspace

Revision ID: 0a86cbe6d28f
Revises: 6b2c9d4e8a10
Create Date: 2026-12-05 23:08:52.399371

"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0a86cbe6d28f"
down_revision = "6b2c9d4e8a10"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "researchaccount",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("invitation_digest", sa.String(length=64), nullable=True),
        sa.Column("invitation_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
        sa.UniqueConstraint("invitation_digest"),
    )
    op.create_table(
        "researchaccountevent",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("operator", sa.String(length=255), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["researchaccount.user_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "researchproject",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["researchaccount.user_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner_id", "request_id"),
    )
    op.create_table(
        "researchsession",
        sa.Column("token_digest", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["researchaccount.user_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("token_digest"),
    )
    op.create_index(
        op.f("ix_researchsession_user_id"), "researchsession", ["user_id"], unique=False
    )
    op.create_table(
        "researchconversation",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"], ["researchproject.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id"),
        sa.UniqueConstraint("project_id", "id"),
    )
    op.create_table(
        "researchmessage",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("content", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id", "conversation_id"],
            ["researchconversation.project_id", "researchconversation.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "conversation_id", "request_id"),
    )


def downgrade() -> None:
    op.drop_table("researchmessage")
    op.drop_table("researchconversation")
    op.drop_index(op.f("ix_researchsession_user_id"), table_name="researchsession")
    op.drop_table("researchsession")
    op.drop_table("researchproject")
    op.drop_table("researchaccountevent")
    op.drop_table("researchaccount")
