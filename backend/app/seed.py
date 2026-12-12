"""Load the seed catalog in seed/ into a new account, under the name it asks for.

Run `uv run python -m app.seed` on a migrated database. It asks for the name of the account it
makes at the terminal, or reads it from stdin. Each run creates another account, outside the
rules of sign-up, since whoever runs it runs the instance, and embeds its items for search and
their functions, which spends credits. The account has no passkey: the command prints a recovery
code, with which *Use a code* on the start screen makes its first (ADR-0043).
"""

import asyncio
import json
import sys
import uuid
from datetime import UTC, datetime

from pydantic import TypeAdapter, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.accounts import add_account, name_is_taken
from app.auth.one_time_codes import set_recovery_code
from app.auth.recovery_code import print_recovery_code
from app.auth.schemas import AccountName
from app.catalog.notes import replace_notes
from app.catalog.photos import PhotoStore
from app.catalog.schemas import ItemInput
from app.catalog.service import save_item, save_photo
from app.commands import open_command, read_line
from app.config import BACKEND_DIR
from app.errors import ApiError
from app.llm.embeddings import OpenRouterEmbeddings
from app.models import Account
from app.profile.schemas import ProfileInput
from app.search.functions import embed_account_functions
from app.search.index import EmbedCounts, embed_account

SEED_DIR = BACKEND_DIR / "seed"


def read_seed_items() -> list[tuple[uuid.UUID, ItemInput]]:
    """The items of seed/items.json, checked as the item API checks a request body."""
    items = json.loads((SEED_DIR / "items.json").read_text(encoding="utf-8"))
    return [(uuid.UUID(item.pop("id")), ItemInput.model_validate(item)) for item in items]


def read_seed_profile() -> ProfileInput:
    """The notes about the person of seed/profile.json, checked as the profile API checks a
    request body."""
    profile = json.loads((SEED_DIR / "profile.json").read_text(encoding="utf-8"))
    return ProfileInput.model_validate(profile)


async def load_seed(
    session: AsyncSession,
    photos: PhotoStore,
    embeddings: OpenRouterEmbeddings,
    name: str,
) -> Account:
    """Create an account with the name and no passkey, save the seed items and photos into it
    through the service functions of the item API, save the notes about the person as the
    profile API does, embed the items and their functions as the backfill does, and return the
    account.

    Without an OpenRouter key, or when a request fails, what is left stays without embeddings
    until the backfill runs, and stderr says so.
    """
    items = read_seed_items()
    profile = read_seed_profile()
    account = add_account(session, name, datetime.now(UTC))
    await session.commit()
    for item_id, item in items:
        await save_item(session, account.id, item_id, item, embeddings.model)
    # After the items, because the notes link to them
    await replace_notes(session, account.id, None, profile.notes, datetime.now(UTC))
    await session.commit()
    for path in sorted((SEED_DIR / "photos").glob("*.jpg")):
        await save_photo(
            session, photos, account.id, uuid.UUID(path.stem), path.read_bytes(), "image/jpeg"
        )
    try:
        await embed_account(session, embeddings, account.id, EmbedCounts())
        await embed_account_functions(session, embeddings, account.id, EmbedCounts())
    except ApiError as error:
        print(f"The seed is not fully embedded: {error.message}", file=sys.stderr)
        print("`uv run python -m app.search.backfill` embeds the rest.", file=sys.stderr)
    return account


def read_name() -> str | None:
    """The new account's name from stdin, or None, with the reason on stderr."""
    try:
        return TypeAdapter(AccountName).validate_python(read_line("Name of the new account: "))
    except ValidationError:
        print("A name has 3 to 40 characters.", file=sys.stderr)
        return None


async def main() -> int:
    async with open_command() as command, command.session() as session:
        name = read_name()
        if name is None:
            return 1
        if await name_is_taken(session, name):
            print("An account has this name already.", file=sys.stderr)
            return 1
        await session.commit()
        account = await load_seed(
            session,
            PhotoStore(command.settings.photo_dir),
            command.embeddings,
            name,
        )
        code = await set_recovery_code(session, account.id, datetime.now(UTC))
    print(f"Created the account {account.name} with the seed catalog.")
    print_recovery_code(account.name, code)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
