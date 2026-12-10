"""Store the content in the clear: drop the account keys that the instance key wrapped, and store
the items, the notes, the verdicts, the Before you buy sessions and the conversation unsealed

The project makes no data migrations: a database with any account is refused, and its catalogs
come back through an export and an import.

Revision ID: 8e2b6d4f1a93
Revises: c7f3a91d2b64
Create Date: 2026-12-10 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from alembic.util import CommandError

revision: str = "8e2b6d4f1a93"
down_revision: str | Sequence[str] | None = "c7f3a91d2b64"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# What the person who runs the instance reads in the start's log when the database has accounts
REFUSAL = (
    "This database holds catalogs sealed by an instance key, which this version no longer "
    "reads, so nothing changed. Export each catalog with the version before (Settings, Export "
    "and import, Export catalog), empty the data directory, start this version, create the "
    "accounts again and import the archives."
)
DOWNGRADE_REFUSAL = (
    "This database holds catalogs in the clear, which the version before cannot read, so "
    "nothing changed. Export each catalog, and import it into the version before."
)

# The columns whose type changes, by table: the sealed bytes become text or JSON.
COLUMNS = {
    "items": {"payload": sa.JSON()},
    "notes": {"text": sa.Text()},
    "pair_verdicts": {"verdict": sa.JSON()},
    "before_you_buy_sessions": {"thing": sa.JSON(), "messages": sa.JSON()},
    "assistant_messages": {"text": sa.Text(), "answer": sa.JSON()},
    "assistant_summaries": {"text": sa.Text()},
}


def _refuse_accounts(message: str) -> None:
    """Raise with `message` when the database holds an account, whose content the change of the
    columns would not convert. The run's one transaction then leaves the database as it was."""
    if context.is_offline_mode():
        return
    if op.get_bind().execute(sa.text("SELECT 1 FROM accounts LIMIT 1")).first() is not None:
        raise CommandError(message)


def upgrade() -> None:
    _refuse_accounts(REFUSAL)
    with op.batch_alter_table("accounts", schema=None) as batch_op:
        batch_op.drop_column("wrapped_key")
    for table, columns in COLUMNS.items():
        with op.batch_alter_table(table, schema=None) as batch_op:
            for column, type_ in columns.items():
                batch_op.alter_column(
                    column, existing_type=sa.LargeBinary(), type_=type_, existing_nullable=False
                )


def downgrade() -> None:
    _refuse_accounts(DOWNGRADE_REFUSAL)
    for table, columns in COLUMNS.items():
        with op.batch_alter_table(table, schema=None) as batch_op:
            for column, type_ in columns.items():
                batch_op.alter_column(
                    column, existing_type=type_, type_=sa.LargeBinary(), existing_nullable=False
                )
    with op.batch_alter_table("accounts", schema=None) as batch_op:
        batch_op.add_column(sa.Column("wrapped_key", sa.LargeBinary(), nullable=False))
