"""Number the items of an account

Revision ID: 4f1c9a7b2e63
Revises: 7b961f4d7896
Create Date: 2026-10-12 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "4f1c9a7b2e63"
down_revision: str | Sequence[str] | None = "7b961f4d7896"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The items that exist get their numbers in the order of their creation, and each account's
    # counter continues after its last item.
    op.add_column("items", sa.Column("number", sa.Integer(), nullable=True))
    op.execute(
        """
        UPDATE items SET number = numbered.number
        FROM (
            SELECT account_id, id,
                   row_number() OVER (PARTITION BY account_id ORDER BY creation_time, id) AS number
            FROM items
        ) AS numbered
        WHERE items.account_id = numbered.account_id AND items.id = numbered.id
        """
    )
    op.alter_column("items", "number", nullable=False)
    op.create_unique_constraint("uq_items_account_id_number", "items", ["account_id", "number"])
    op.add_column(
        "accounts",
        sa.Column("last_item_number", sa.Integer(), server_default="0", nullable=False),
    )
    op.execute(
        """
        UPDATE accounts SET last_item_number = counted.last_number
        FROM (SELECT account_id, max(number) AS last_number FROM items GROUP BY account_id) AS counted
        WHERE accounts.id = counted.account_id
        """
    )


def downgrade() -> None:
    op.drop_column("accounts", "last_item_number")
    op.drop_constraint("uq_items_account_id_number", "items", type_="unique")
    op.drop_column("items", "number")
