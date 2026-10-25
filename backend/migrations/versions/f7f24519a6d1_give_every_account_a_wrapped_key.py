"""Give every account a wrapped key

Revision ID: f7f24519a6d1
Revises: 70f91cb51ffe
Create Date: 2026-10-25 00:49:59.888256
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f7f24519a6d1"
down_revision: str | Sequence[str] | None = "70f91cb51ffe"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # No data is migrated (ADR-0028): without the tokens, nothing can make the accounts' keys.
    # Every account goes with its rows through the cascades, and its photo folder through the
    # queue, which the periodic job empties (ADR-0027).
    op.execute("INSERT INTO photo_deletions (account_id, photo_file) SELECT id, NULL FROM accounts")
    op.execute("DELETE FROM accounts")
    op.add_column("accounts", sa.Column("wrapped_key", sa.LargeBinary(), nullable=False))


def downgrade() -> None:
    op.drop_column("accounts", "wrapped_key")
