"""Replace the descriptive fields with notes

Revision ID: 1c4d7854a0b5
Revises: 634eeaf5c98d
Create Date: 2026-10-11 09:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "1c4d7854a0b5"
down_revision: str | Sequence[str] | None = "634eeaf5c98d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "notes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=True),
        sa.Column("related_item_id", sa.Uuid(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["account_id", "item_id"], ["items.account_id", "items.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["account_id", "related_item_id"],
            ["items.account_id", "items.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_notes_account_id_item_id", "notes", ["account_id", "item_id"])
    # Every table has row-level security with no policy (ADR-0013).
    op.execute("ALTER TABLE notes ENABLE ROW LEVEL SECURITY")
    # The descriptions become no notes: there is no data migration (docs/backlog.md).
    op.drop_column("items", "description")
    op.drop_column("items", "tags")
    op.drop_column("items", "material")
    op.drop_column("items", "weight")
    op.drop_column("items", "dimensions_cm")


def downgrade() -> None:
    # The fields come back empty, and the notes are lost.
    columns = [
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("tags", postgresql.ARRAY(sa.Text()), nullable=True),
        sa.Column("material", sa.Text(), nullable=True),
        sa.Column("weight", sa.Double(), nullable=True),
        sa.Column("dimensions_cm", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    ]
    for column in columns:
        op.add_column("items", column)
    op.execute(
        "UPDATE items SET description = '', tags = '{}', material = 'mixed', weight = 0, "
        """dimensions_cm = '{"width": 0, "height": 0, "depth": 0}'"""
    )
    for column in columns:
        op.alter_column("items", column.name, nullable=False)
    op.drop_index("ix_notes_account_id_item_id", table_name="notes")
    op.drop_table("notes")
