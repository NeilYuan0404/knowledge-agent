"""Add the model_request table: token usage per model request.

Metadata only (ADR 0002): it has no column for Message content.

Revision ID: 3f8e1c2a7b55
Revises: 6b2c9d4e8a10
"""
from alembic import op
import sqlalchemy as sa

revision = "3f8e1c2a7b55"
down_revision = "6b2c9d4e8a10"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "model_request",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("model", sa.String(255), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("estimated", sa.Boolean(), nullable=False),
        sa.Column("outcome", sa.String(32), nullable=False),
    )
    op.create_index(
        "ix_model_request_created_at", "model_request", ["created_at"]
    )


def downgrade():
    op.drop_index("ix_model_request_created_at", table_name="model_request")
    op.drop_table("model_request")
