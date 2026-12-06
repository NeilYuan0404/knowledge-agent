"""Persist Research OS objectives and model attempts

Revision ID: db542490dc1a
Revises: 0a86cbe6d28f
"""

import sqlalchemy as sa
from alembic import op

revision = "db542490dc1a"
down_revision = "0a86cbe6d28f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "researchmessage",
        sa.Column("author", sa.String(12), nullable=False, server_default="researcher"),
    )
    op.create_table(
        "researchobjective",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("previous_id", sa.Uuid()),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("content", sa.String(), nullable=False),
        sa.Column("options", sa.JSON(), nullable=False),
        sa.Column("follow_up", sa.String()),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("results", sa.JSON(), nullable=False),
        sa.Column("events", sa.JSON(), nullable=False),
        sa.Column("failure", sa.String(40)),
        sa.Column("retry_after", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "id"),
        sa.UniqueConstraint("project_id", "request_id"),
        sa.UniqueConstraint("project_id", "previous_id"),
        sa.ForeignKeyConstraint(
            ["project_id", "conversation_id"],
            ["researchconversation.project_id", "researchconversation.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "previous_id"],
            ["researchobjective.project_id", "researchobjective.id"],
            ondelete="CASCADE",
        ),
    )
    op.create_table(
        "researchmodelattempt",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("objective_id", sa.Uuid(), nullable=False),
        sa.Column("researcher_id", sa.Uuid(), nullable=False),
        sa.Column("step", sa.String(40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("tokens", sa.Integer(), nullable=False),
        sa.UniqueConstraint("objective_id", "step"),
        sa.ForeignKeyConstraint(
            ["project_id", "objective_id"],
            ["researchobjective.project_id", "researchobjective.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["researcher_id"], ["researchaccount.user_id"], ondelete="CASCADE"
        ),
    )
    op.create_index(
        op.f("ix_researchmodelattempt_researcher_id"),
        "researchmodelattempt",
        ["researcher_id"],
    )


def downgrade() -> None:
    op.drop_table("researchmodelattempt")
    op.drop_table("researchobjective")
    op.drop_column("researchmessage", "author")
