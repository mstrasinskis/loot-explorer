"""Creating accounts, finding them by token, and deleting them."""

import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.tokens import hash_token, is_well_formed, new_token
from app.catalog import photos
from app.models import Account


async def create_account(session: AsyncSession) -> tuple[Account, str]:
    """Create an account, and return it with its token, which the database never holds."""
    token = new_token()
    account = Account(id=uuid.uuid4(), token_hash=hash_token(token), created_at=datetime.now(UTC))
    session.add(account)
    await session.commit()
    return account, token


async def find_account(session: AsyncSession, token: str) -> Account | None:
    """The account that `token` belongs to. A malformed token is rejected without a query."""
    if not is_well_formed(token):
        return None
    return await session.scalar(select(Account).where(Account.token_hash == hash_token(token)))


async def delete_account(session: AsyncSession, photo_dir: Path, account_id: uuid.UUID) -> None:
    """Delete an account. Its items, their embedding entries and its usage records go with it,
    by their foreign keys, and its photo directory after the commit.

    The files go last, as in delete_item(): a failed removal leaves orphaned files, never an
    account whose token still works.
    """
    await session.execute(delete(Account).where(Account.id == account_id))
    await session.commit()
    await photos.delete_account_photos(photo_dir, account_id)
