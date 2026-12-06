"""Persist Project literature search receipts and Source snapshots.

Revision ID: 4da78a841cd2
Revises: db542490dc1a
"""

import sqlalchemy as sa
from alembic import op

revision = "4da78a841cd2"
down_revision = "db542490dc1a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_researchmessage_project_id", "researchmessage", ["project_id", "id"]
    )
    op.create_table(
        "researchliteraturesearch",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("objective_id", sa.Uuid(), nullable=False, unique=True),
        sa.Column("message_id", sa.BigInteger(), nullable=False, unique=True),
        sa.Column("searched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("receipt", sa.JSON(), nullable=False),
        sa.UniqueConstraint("project_id", "id"),
        sa.ForeignKeyConstraint(
            ["project_id", "objective_id"],
            ["researchobjective.project_id", "researchobjective.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "message_id"],
            ["researchmessage.project_id", "researchmessage.id"],
            ondelete="CASCADE",
        ),
    )
    op.create_table(
        "researchliteraturesource",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("search_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("record", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id", "search_id"],
            ["researchliteraturesearch.project_id", "researchliteraturesearch.id"],
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_researchliteraturesource_project_search",
        "researchliteraturesource",
        ["project_id", "search_id"],
    )


def downgrade() -> None:
    op.drop_table("researchliteraturesource")
    op.drop_table("researchliteraturesearch")
    op.drop_constraint("uq_researchmessage_project_id", "researchmessage", type_="unique")
