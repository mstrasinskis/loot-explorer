"""Add the pair verdicts: what the judge of the search for replaceable things said of a pair of
items (docs/adr/0036-decluttering-in-the-chat.md)

Revision ID: 31ac23bf7e30
Revises: dd9ef2740819
Create Date: 2026-11-21 23:32:43.627496
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "31ac23bf7e30"
down_revision: str | Sequence[str] | None = "dd9ef2740819"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "pair_verdicts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("first_item_id", sa.Uuid(), nullable=False),
        sa.Column("second_item_id", sa.Uuid(), nullable=False),
        sa.Column("verdict", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["account_id", "first_item_id"], ["items.account_id", "items.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["account_id", "second_item_id"], ["items.account_id", "items.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("pair_verdicts", schema=None) as batch_op:
        batch_op.create_index(
            "ix_pair_verdicts_pair", ["account_id", "first_item_id", "second_item_id"], unique=True
        )


def downgrade() -> None:
    with op.batch_alter_table("pair_verdicts", schema=None) as batch_op:
        batch_op.drop_index("ix_pair_verdicts_pair")

    op.drop_table("pair_verdicts")
