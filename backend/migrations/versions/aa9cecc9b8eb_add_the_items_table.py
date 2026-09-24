"""Add the items table

Revision ID: aa9cecc9b8eb
Revises: 26c5948336b4
Create Date: 2026-09-24 22:15:14.593084
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "aa9cecc9b8eb"
down_revision: str | Sequence[str] | None = "26c5948336b4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "items",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("creation_time", sa.BigInteger(), nullable=False),
        sa.Column("last_edited_time", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("long_description", sa.Text(), nullable=True),
        sa.Column("size", sa.Text(), nullable=False),
        sa.Column("tags", sa.ARRAY(sa.Text()), nullable=False),
        sa.Column("color", sa.Text(), nullable=False),
        sa.Column("material", sa.Text(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("orientation", sa.Text(), nullable=False),
        sa.Column("purchase_date", sa.BigInteger(), nullable=False),
        sa.Column("purchase_date_input", sa.Text(), nullable=False),
        sa.Column("purchase_price", sa.Double(), nullable=False),
        sa.Column("annual_upkeep", sa.Double(), nullable=False),
        sa.Column("annual_usage_frequency", sa.Double(), nullable=False),
        sa.Column("usage_frequency_input", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("stored_in", sa.Text(), nullable=False),
        sa.Column("is_container", sa.Boolean(), nullable=False),
        sa.Column("is_present", sa.Boolean(), nullable=False),
        sa.Column("weight", sa.Double(), nullable=False),
        sa.Column("volume_estimate", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("detected", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("account_id", "id"),
    )


def downgrade() -> None:
    op.drop_table("items")
