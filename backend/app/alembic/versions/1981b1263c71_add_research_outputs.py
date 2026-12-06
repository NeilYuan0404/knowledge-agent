"""Persist Research Outputs and their exact revisions."""

import sqlalchemy as sa
from alembic import op

revision = "1981b1263c71"
down_revision = "f01ad975c1d0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "researchoutput",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "project_id",
            sa.Uuid(),
            sa.ForeignKey("researchproject.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("language", sa.String(80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "request_id"),
    )
    op.create_index("ix_researchoutput_project_id", "researchoutput", ["project_id"])
    op.create_table(
        "researchoutputrevision",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "output_id",
            sa.Uuid(),
            sa.ForeignKey("researchoutput.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("base_id", sa.Uuid(), nullable=True),
        sa.Column("source_revision_id", sa.Uuid(), nullable=True),
        sa.Column("content", sa.String(), nullable=False),
        sa.Column("citations", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("review_request_id", sa.Uuid(), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("output_id", "request_id"),
        sa.UniqueConstraint("output_id", "number"),
        sa.UniqueConstraint("output_id", "review_request_id"),
    )


def downgrade() -> None:
    op.drop_table("researchoutputrevision")
    op.drop_table("researchoutput")
