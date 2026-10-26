"""Make the token optional, and give the challenges a purpose

Revision ID: a690e5ad6ea3
Revises: 92e73a10641c
Create Date: 2026-10-25 21:10:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a690e5ad6ea3"
down_revision: str | Sequence[str] | None = "92e73a10641c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # An account created with a passkey has no token (ADR-0031): the two columns go NULL together.
    op.alter_column("accounts", "token_hash", existing_type=sa.LargeBinary(), nullable=True)
    op.alter_column("accounts", "wrapped_key", existing_type=sa.LargeBinary(), nullable=True)
    op.create_check_constraint(
        "ck_accounts_token_with_its_key", "accounts", "(token_hash IS NULL) = (wrapped_key IS NULL)"
    )
    # A challenge lives five minutes, so a ceremony in flight across the deploy starts again,
    # and the new column needs no default.
    op.execute("DELETE FROM passkey_challenges")
    op.add_column("passkey_challenges", sa.Column("purpose", sa.Text(), nullable=False))
    op.add_column("passkey_challenges", sa.Column("new_account_id", sa.Uuid(), nullable=True))


def downgrade() -> None:
    op.drop_column("passkey_challenges", "new_account_id")
    op.drop_column("passkey_challenges", "purpose")
    op.drop_constraint("ck_accounts_token_with_its_key", "accounts", type_="check")
    # Fails while an account without a token exists: such an account has no place below.
    op.alter_column("accounts", "wrapped_key", existing_type=sa.LargeBinary(), nullable=False)
    op.alter_column("accounts", "token_hash", existing_type=sa.LargeBinary(), nullable=False)
