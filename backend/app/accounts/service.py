"""Creating accounts, finding them by token, and deleting them."""

import hashlib
import hmac
import uuid
from datetime import UTC, datetime

from pydantic import SecretStr
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.tokens import hash_token, is_well_formed, new_token
from app.catalog.photos import PhotoStore
from app.db import Base
from app.models import Account


def signup_password_matches(signup_password: SecretStr | None, given: str | None) -> bool:
    """Whether `given` lets a request create an account. Without a sign-up password, anyone may."""
    if signup_password is None:
        return True
    if given is None:
        return False
    # Digests of equal length, so that the comparison takes as long for any guess.
    return hmac.compare_digest(
        hashlib.sha256(given.encode()).digest(),
        hashlib.sha256(signup_password.get_secret_value().encode()).digest(),
    )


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


async def delete_account(session: AsyncSession, photos: PhotoStore, account_id: uuid.UUID) -> None:
    """Delete an account in three steps, so that a failure leaves an account that can be deleted
    again rather than photos that nothing points to:

    1. every row of the account but its own, in one commit. Nothing of the account can be read
       after it, the photos included, since the API serves a photo only through its item.
    2. its photos, the whole folder, which the store finds without the rows.
    3. the account's row, and its token stops working.

    A failure of the store leaves a working token on an empty catalog, and the next deletion
    removes the photos that are left. A photo that another tab stores between the last two steps
    stays behind.
    """
    # Children first, though the foreign keys would cascade from their parents anyway
    for table in reversed(Base.metadata.sorted_tables):
        if table is not Account.__table__ and "account_id" in table.c:
            await session.execute(delete(table).where(table.c.account_id == account_id))
    await session.commit()
    await photos.delete_account(account_id)
    await session.execute(delete(Account).where(Account.id == account_id))
    await session.commit()
