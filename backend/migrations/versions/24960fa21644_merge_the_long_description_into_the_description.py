"""Merge the long description into the description

Revision ID: 24960fa21644
Revises: a6d63f1cf7e1
Create Date: 2026-09-27 15:40:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "24960fa21644"
down_revision: str | Sequence[str] | None = "a6d63f1cf7e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The item API's limit of a description
MAX_DESCRIPTION_LENGTH = 2_000

OLD_ITEM_SEARCH_TSV = (
    "setweight(to_tsvector('english'::regconfig, name), 'A'::\"char\")"
    " || setweight(to_tsvector('english'::regconfig, description || ' '::text"
    " || join_tags(tags)), 'B'::\"char\")"
    " || setweight(to_tsvector('english'::regconfig, COALESCE(long_description, ''::text)"
    " || ' '::text || category || ' '::text || color || ' '::text || material), 'C'::\"char\")"
)
NEW_ITEM_SEARCH_TSV = (
    "setweight(to_tsvector('english'::regconfig, name), 'A'::\"char\")"
    " || setweight(to_tsvector('english'::regconfig, description || ' '::text"
    " || join_tags(tags)), 'B'::\"char\")"
    " || setweight(to_tsvector('english'::regconfig, category || ' '::text || color"
    " || ' '::text || material), 'C'::\"char\")"
)


def search_tsv(expression: str) -> sa.Column[str]:
    return sa.Column(
        "search_tsv",
        postgresql.TSVECTOR(),
        sa.Computed(expression, persisted=True),
        nullable=False,
    )


def upgrade() -> None:
    # The generated column reads long_description, so it goes first and comes back last.
    op.drop_column("items", "search_tsv")
    # The long description becomes the description, clipped to the API's limit, so that the next
    # save of the item passes validation.
    op.execute(
        f"UPDATE items SET description = left(long_description, {MAX_DESCRIPTION_LENGTH})"
        " WHERE long_description IS NOT NULL AND long_description <> ''"
    )
    op.drop_column("items", "long_description")
    op.add_column("items", search_tsv(NEW_ITEM_SEARCH_TSV))


def downgrade() -> None:
    # The merged text stays in the description. Nothing tells which part was the long one.
    op.drop_column("items", "search_tsv")
    op.add_column("items", sa.Column("long_description", sa.Text(), nullable=True))
    op.add_column("items", search_tsv(OLD_ITEM_SEARCH_TSV))
