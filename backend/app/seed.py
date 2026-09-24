"""Load the seed catalog in seed/ into a new account, and print the account's token.

Run `uv run python -m app.seed` on a migrated database. Each run creates another account. The
token goes to stdout and nowhere else, because it is the account's only credential.
"""

import asyncio
import json
import sys
import uuid
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.service import create_account
from app.catalog.schemas import ItemInput
from app.catalog.service import save_item, save_photo
from app.config import BACKEND_DIR, Settings
from app.db import create_engine

SEED_DIR = BACKEND_DIR / "seed"


def read_seed_items() -> list[tuple[uuid.UUID, ItemInput]]:
    """The items of seed/items.json, checked as the item API checks a request body."""
    items = json.loads((SEED_DIR / "items.json").read_text(encoding="utf-8"))
    return [(uuid.UUID(item.pop("id")), ItemInput.model_validate(item)) for item in items]


async def load_seed(session: AsyncSession, photo_dir: Path) -> str:
    """Create an account, save the seed items and photos into it through the service functions
    of the item API, and return the account's token."""
    items = read_seed_items()
    account, token = await create_account(session)
    for item_id, item in items:
        await save_item(session, account.id, item_id, item)
    for path in sorted((SEED_DIR / "photos").glob("*.jpg")):
        await save_photo(
            session, photo_dir, account.id, uuid.UUID(path.stem), path.read_bytes(), "image/jpeg"
        )
    return token


async def main() -> None:
    settings = Settings()
    engine = create_engine(settings)
    try:
        # As the app's sessions, because the service functions read objects after a commit.
        async with AsyncSession(engine, expire_on_commit=False) as session:
            token = await load_seed(session, settings.photo_dir)
    finally:
        await engine.dispose()
    print("Created an account with the seed catalog. Its token:", file=sys.stderr)
    print(token)


if __name__ == "__main__":
    asyncio.run(main())
