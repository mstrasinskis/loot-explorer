"""Index the foreign keys that had no index: a deleted row's referrers were found by reading
the whole table

Revision ID: c7f3a91d2b64
Revises: e4a7c2d9b8f1
Create Date: 2026-11-24 12:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "c7f3a91d2b64"
down_revision: str | Sequence[str] | None = "e4a7c2d9b8f1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("notes", schema=None) as batch_op:
        batch_op.create_index(
            "ix_notes_account_id_related_item_id", ["account_id", "related_item_id"], unique=False
        )
    with op.batch_alter_table("pair_verdicts", schema=None) as batch_op:
        batch_op.create_index(
            "ix_pair_verdicts_account_id_second_item_id",
            ["account_id", "second_item_id"],
            unique=False,
        )
    with op.batch_alter_table("passkey_challenges", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_passkey_challenges_account_id"), ["account_id"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("passkey_challenges", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_passkey_challenges_account_id"))
    with op.batch_alter_table("pair_verdicts", schema=None) as batch_op:
        batch_op.drop_index("ix_pair_verdicts_account_id_second_item_id")
    with op.batch_alter_table("notes", schema=None) as batch_op:
        batch_op.drop_index("ix_notes_account_id_related_item_id")
