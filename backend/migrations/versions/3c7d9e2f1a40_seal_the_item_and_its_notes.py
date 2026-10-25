"""Seal the item and its notes

Revision ID: 3c7d9e2f1a40
Revises: 08f200011dec
Create Date: 2026-10-25 20:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "3c7d9e2f1a40"
down_revision: str | Sequence[str] | None = "08f200011dec"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The item's fields that go into its payload, with their column types
_FIELDS = [
    ("name", sa.Text()),
    ("colors", sa.ARRAY(sa.Text())),
    ("category", sa.Text()),
    ("purchase_date", sa.BigInteger()),
    ("purchase_price", sa.Double()),
    ("annual_upkeep", sa.Double()),
    ("days_between_uses", sa.Double()),
    ("is_container", sa.Boolean()),
]


def _delete_every_account() -> None:
    # No data is migrated (ADR-0028): without the tokens, nothing can seal the rows that exist.
    # Every account goes with its rows through the cascades, and its photo folder through the
    # queue, which the periodic job empties (ADR-0027).
    op.execute("INSERT INTO photo_deletions (account_id, photo_file) SELECT id, NULL FROM accounts")
    op.execute("DELETE FROM accounts")


def upgrade() -> None:
    _delete_every_account()
    # The functions go into the item's payload, with its fields.
    op.drop_index("ix_item_functions_account_id_item_id", table_name="item_functions")
    op.drop_table("item_functions")
    for name, _ in _FIELDS:
        op.drop_column("items", name)
    op.add_column("items", sa.Column("payload", sa.LargeBinary(), nullable=False))
    op.drop_column("notes", "text")
    op.add_column("notes", sa.Column("text", sa.LargeBinary(), nullable=False))


def downgrade() -> None:
    _delete_every_account()
    op.drop_column("notes", "text")
    op.add_column("notes", sa.Column("text", sa.Text(), nullable=False))
    op.drop_column("items", "payload")
    for name, column_type in _FIELDS:
        op.add_column("items", sa.Column(name, column_type, nullable=False))
    op.create_table(
        "item_functions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("source_hash", sa.LargeBinary(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["account_id", "item_id"], ["items.account_id", "items.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_item_functions_account_id_item_id", "item_functions", ["account_id", "item_id"]
    )
    op.execute("ALTER TABLE item_functions ENABLE ROW LEVEL SECURITY")
