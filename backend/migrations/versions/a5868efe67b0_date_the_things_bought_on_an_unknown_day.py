"""Date the things whose purchase date was unknown, -1, on the day they entered the catalog, as a new
thing left on *Brand New* is dated: the purchase date is no longer unknown. A downgrade leaves the
dates, since nothing tells the ones that were unknown from the others.

Revision ID: a5868efe67b0
Revises: dc9a0e69e791
Create Date: 2026-12-14 18:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "a5868efe67b0"
down_revision: str | Sequence[str] | None = "dc9a0e69e791"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The payload is the JSON of app/catalog/content.py, and the creation time Unix milliseconds
    op.execute(
        "UPDATE items SET payload = json_set(payload, '$.purchase_date', creation_time) "
        "WHERE json_extract(payload, '$.purchase_date') = -1"
    )


def downgrade() -> None:
    pass
