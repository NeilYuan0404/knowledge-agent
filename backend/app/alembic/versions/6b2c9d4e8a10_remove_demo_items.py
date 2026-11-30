"""Remove the template demo item table.

Revision ID: 6b2c9d4e8a10
Revises: fe56fa70289e
"""
from alembic import op
import sqlalchemy as sa

revision = "6b2c9d4e8a10"
down_revision = "fe56fa70289e"
branch_labels = None
depends_on = None

def upgrade():
    op.drop_table("item")

def downgrade():
    op.create_table(
        "item",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.String(255), nullable=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
