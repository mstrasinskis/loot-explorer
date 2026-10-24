"""Creating accounts, finding them by token, and deleting them."""

import hashlib
import hmac
import uuid
from datetime import UTC, datetime

from pydantic import SecretStr
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.tokens import hash_token, is_well_formed, new_token
from app.catalog.photo_deletions import queue_photo_deletion
from app.crypto import new_wrapped_key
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
    token, account_id = new_token(), uuid.uuid4()
    account = Account(
        id=account_id,
        token_hash=hash_token(token),
        wrapped_key=new_wrapped_key(token, account_id),
        created_at=datetime.now(UTC),
    )
    session.add(account)
    await session.commit()
    return account, token


async def find_account(session: AsyncSession, token: str) -> Account | None:
    """The account that `token` belongs to. A malformed token is rejected without a query."""
    if not is_well_formed(token):
        return None
    return await session.scalar(select(Account).where(Account.token_hash == hash_token(token)))


async def delete_account(session: AsyncSession, account_id: uuid.UUID) -> None:
    """Delete the account, with every row of it through the cascades, and queue its photos, in one
    commit. The token stops working at once, and the photos go with the queue
    (app/catalog/photo_deletions.py), so a failure of the store leaves them queued, not lost."""
    queue_photo_deletion(session, account_id, None)
    await session.execute(delete(Account).where(Account.id == account_id))
    await session.commit()
