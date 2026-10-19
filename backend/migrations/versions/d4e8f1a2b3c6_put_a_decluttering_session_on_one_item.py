"""Put a decluttering session on one item

Revision ID: d4e8f1a2b3c6
Revises: 6c2f8d1a9e35
Create Date: 2026-10-19 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d4e8f1a2b3c6"
down_revision: str | Sequence[str] | None = "6c2f8d1a9e35"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # A session is on one item now, with the snapshot of its target in place of a group's, and
    # an outcome. The sessions on a group are of the old shape and go; a trial that one of them
    # started loses its session, as the foreign key says. The analyses go with the discovery.
    op.execute("DELETE FROM decluttering_sessions")
    op.drop_column("decluttering_sessions", "group")
    op.add_column("decluttering_sessions", sa.Column("item_id", sa.Uuid(), nullable=False))
    op.add_column(
        "decluttering_sessions",
        sa.Column("target", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    )
    op.add_column("decluttering_sessions", sa.Column("outcome", sa.Text(), nullable=True))
    op.create_foreign_key(
        "decluttering_sessions_account_id_item_id_fkey",
        "decluttering_sessions",
        "items",
        ["account_id", "item_id"],
        ["account_id", "id"],
        ondelete="CASCADE",
    )
    op.drop_table("decluttering_analyses")


def downgrade() -> None:
    op.create_table(
        "decluttering_analyses",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("groups", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("item_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("usage", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("account_id"),
    )
    op.execute("ALTER TABLE decluttering_analyses ENABLE ROW LEVEL SECURITY")
    op.execute("DELETE FROM decluttering_sessions")
    op.drop_constraint(
        "decluttering_sessions_account_id_item_id_fkey",
        "decluttering_sessions",
        type_="foreignkey",
    )
    op.drop_column("decluttering_sessions", "outcome")
    op.drop_column("decluttering_sessions", "target")
    op.drop_column("decluttering_sessions", "item_id")
    op.add_column(
        "decluttering_sessions",
        sa.Column("group", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    )
