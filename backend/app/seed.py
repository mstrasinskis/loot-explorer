"""Load the seed catalog in seed/ into a new account, and print the account's token.

Run `uv run python -m app.seed` on a migrated database. Each run creates another account, and
embeds its items for search, which spends credits. The token goes to stdout and nowhere else,
because it is the account's only credential.
"""

import asyncio
import json
import sys
import uuid

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.service import create_account
from app.catalog.photos import DirectoryPhotoStore, PhotoStore
from app.catalog.schemas import ItemInput
from app.catalog.service import save_item, save_photo
from app.config import BACKEND_DIR, Settings
from app.db import create_engine
from app.errors import ApiError
from app.llm.embeddings import OpenRouterEmbeddings
from app.search.index import EmbedCounts, embed_account

SEED_DIR = BACKEND_DIR / "seed"


def read_seed_items() -> list[tuple[uuid.UUID, ItemInput]]:
    """The items of seed/items.json, checked as the item API checks a request body."""
    items = json.loads((SEED_DIR / "items.json").read_text(encoding="utf-8"))
    return [(uuid.UUID(item.pop("id")), ItemInput.model_validate(item)) for item in items]


async def load_seed(
    session: AsyncSession, photos: PhotoStore, embeddings: OpenRouterEmbeddings
) -> str:
    """Create an account, save the seed items and photos into it through the service functions
    of the item API, embed the items as the backfill does, and return the account's token.

    Without an OpenRouter key, or when the request fails, the items stay without embeddings
    until the backfill runs, and stderr says so.
    """
    items = read_seed_items()
    account, token = await create_account(session)
    for item_id, item in items:
        await save_item(session, account.id, item_id, item, embeddings.model)
    for path in sorted((SEED_DIR / "photos").glob("*.jpg")):
        await save_photo(
            session, photos, account.id, uuid.UUID(path.stem), path.read_bytes(), "image/jpeg"
        )
    try:
        await embed_account(session, embeddings, account.id, EmbedCounts())
    except ApiError as error:
        print(f"The seed items have no embeddings yet: {error.message}", file=sys.stderr)
        print("`uv run python -m app.search.backfill` adds them.", file=sys.stderr)
    return token


async def main() -> None:
    settings = Settings()
    engine = create_engine(settings)
    try:
        # As the app's sessions, because the service functions read objects after a commit.
        async with (
            AsyncSession(engine, expire_on_commit=False) as session,
            httpx.AsyncClient() as http_client,
        ):
            embeddings = OpenRouterEmbeddings(http_client, settings)
            photos = DirectoryPhotoStore(settings.photo_dir)
            token = await load_seed(session, photos, embeddings)
    finally:
        await engine.dispose()
    print("Created an account with the seed catalog. Its token:", file=sys.stderr)
    print(token)


if __name__ == "__main__":
    asyncio.run(main())
