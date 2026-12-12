"""Keep the passkeys alone: the password's hash and what opened a sign-in go, a creation's
challenge holds what the account will be, a passkey keeps its backup flag, and a one-time code
says whether it is a recovery code (docs/adr/0043-accounts-with-passkeys-alone.md)

No data moves. The passkeys there are taken as synced, and the codes as recovery codes, which
every code was, until their next use or their expiry.

Revision ID: a97f283c6c72
Revises: 295e2a0dd8a5
Create Date: 2026-12-12 23:11:11.885245
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a97f283c6c72"
down_revision: str | Sequence[str] | None = "295e2a0dd8a5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _add_with_default(table: str, column: sa.Column, default: str) -> None:
    """Add a NOT NULL column to a table that may have rows: with a default, which fills them as
    SQLite rebuilds the table, then without, as the model has it."""
    name = column.name
    with op.batch_alter_table(table, schema=None) as batch_op:
        column.server_default = sa.DefaultClause(default)
        batch_op.add_column(column)
    with op.batch_alter_table(table, schema=None) as batch_op:
        batch_op.alter_column(name, server_default=None)


def upgrade() -> None:
    with op.batch_alter_table("accounts", schema=None) as batch_op:
        batch_op.drop_column("password_hash")
    with op.batch_alter_table("sign_ins", schema=None) as batch_op:
        batch_op.drop_column("signed_in_by")
    with op.batch_alter_table("passkey_challenges", schema=None) as batch_op:
        batch_op.add_column(sa.Column("name", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("new_account_id", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("signup_password_matched", sa.Boolean(), nullable=True))
    _add_with_default("passkeys", sa.Column("backed_up", sa.Boolean(), nullable=False), "1")
    _add_with_default("one_time_codes", sa.Column("recovery", sa.Boolean(), nullable=False), "1")


def downgrade() -> None:
    with op.batch_alter_table("one_time_codes", schema=None) as batch_op:
        batch_op.drop_column("recovery")
    with op.batch_alter_table("passkeys", schema=None) as batch_op:
        batch_op.drop_column("backed_up")
    with op.batch_alter_table("passkey_challenges", schema=None) as batch_op:
        batch_op.drop_column("signup_password_matched")
        batch_op.drop_column("new_account_id")
        batch_op.drop_column("name")
    # A passkey opened every sign-in there.
    _add_with_default("sign_ins", sa.Column("signed_in_by", sa.Text(), nullable=False), "passkey")
    # A hash that matches no password: the accounts sign in with their passkeys, and a passkey or
    # app.auth.reset_password sets a password.
    _add_with_default("accounts", sa.Column("password_hash", sa.Text(), nullable=False), "")
