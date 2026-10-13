"""Rename the Wannabuy sessions table for Before you buy

Revision ID: 8a90f6b07014
Revises: 3d8f2b6a9c41
Create Date: 2026-10-13 10:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "8a90f6b07014"
down_revision: str | Sequence[str] | None = "3d8f2b6a9c41"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def rename_sessions_table(old: str, new: str) -> None:
    """Rename the table `old` to `new`, with its index and the constraints that Postgres named
    after the table: the primary key, the foreign key, and from Postgres 18 the not-null ones."""
    op.rename_table(old, new)
    op.execute(f"ALTER INDEX ix_{old}_account_id RENAME TO ix_{new}_account_id")
    op.execute(
        f"""
        DO $$
        DECLARE
            old_name text;
        BEGIN
            FOR old_name IN
                SELECT conname FROM pg_constraint
                WHERE conrelid = '{new}'::regclass AND starts_with(conname, '{old}_')
            LOOP
                EXECUTE format(
                    'ALTER TABLE {new} RENAME CONSTRAINT %I TO %I',
                    old_name,
                    '{new}' || substr(old_name, length('{old}') + 1)
                );
            END LOOP;
        END $$
        """
    )


def upgrade() -> None:
    rename_sessions_table("wannabuy_sessions", "before_you_buy_sessions")


def downgrade() -> None:
    rename_sessions_table("before_you_buy_sessions", "wannabuy_sessions")
