"""Close the lists of color and material

Revision ID: 7a7c30e77312
Revises: bc734ef4bec1
Create Date: 2026-10-04 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7a7c30e77312"
down_revision: str | Sequence[str] | None = "bc734ef4bec1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The lists of app/catalog/fields.py at this revision. Before it, the item API took any short text
# for a color or a material, so a row may hold a value outside them, and such a row fails the
# validation of every item of its account.
COLORS = (
    "red",
    "orange",
    "yellow",
    "green",
    "blue",
    "purple",
    "pink",
    "brown",
    "navy",
    "olive",
    "maroon",
    "black",
    "white",
    "gray",
    "beige",
    "silver",
    "gold",
    "rose gold",
    "transparent",
    "black and white",
    "multicolor",
)
MATERIALS = (
    "plastic",
    "metal",
    "glass",
    "wood",
    "ceramic",
    "paper",
    "rubber",
    "leather",
    "cotton",
    "wool",
    "canvas",
    "synthetic",
    "mixed",
)

items = sa.table("items", sa.column("color", sa.Text), sa.column("material", sa.Text))


def upgrade() -> None:
    op.execute(items.update().where(items.c.color.not_in(COLORS)).values(color="multicolor"))
    op.execute(items.update().where(items.c.material.not_in(MATERIALS)).values(material="mixed"))


def downgrade() -> None:
    # The values that the upgrade replaced are gone, and the open columns take the defaults too.
    pass
