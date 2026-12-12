"""Add the one-time codes, which bring in a device that reaches no passkey of the account, and the
code that a challenge of a sign-in with one names (docs/adr/0043-accounts-with-passkeys-alone.md)

Revision ID: 295e2a0dd8a5
Revises: e9baa78c0c9b
Create Date: 2026-12-12 22:36:18.106719
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "295e2a0dd8a5"
down_revision: str | Sequence[str] | None = "e9baa78c0c9b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "one_time_codes",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("code_hash", sa.LargeBinary(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("account_id"),
    )
    with op.batch_alter_table("passkey_challenges", schema=None) as batch_op:
        batch_op.add_column(sa.Column("code_hash", sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("passkey_challenges", schema=None) as batch_op:
        batch_op.drop_column("code_hash")
    op.drop_table("one_time_codes")
