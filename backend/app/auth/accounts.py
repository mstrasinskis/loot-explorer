"""Creating accounts with a token, finding them by their credentials, making and removing the
token, and deleting them."""

import hashlib
import hmac
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from pydantic import SecretStr
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.keys import new_wrapped_key, rewrap_key
from app.auth.sign_ins import find_sign_in
from app.auth.tokens import hash_token, is_well_formed, new_token
from app.catalog.photo_deletions import queue_photo_deletion
from app.crypto import Key
from app.db import lock_database
from app.errors import ApiError
from app.models import Account, Passkey, SignIn


@dataclass(frozen=True)
class Credential:
    """What a request's Bearer secret turned out to be: the account's token, or a sign-in of
    the account that a passkey opened (ADR-0030)."""

    account: Account
    sign_in: SignIn | None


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


async def find_credential(session: AsyncSession, secret: str, now: datetime) -> Credential | None:
    """The account that `secret` opens, by its token or by a sign-in that has not expired."""
    account = await find_account(session, secret)
    if account is not None:
        return Credential(account, None)
    if not is_well_formed(secret):
        return None
    found = await find_sign_in(session, secret, now)
    return None if found is None else Credential(found[1], found[0])


async def make_token(session: AsyncSession, account: Account, account_key: Key) -> str:
    """Give the account a token, which seals the same account key, and return it: a backup key
    for an account created with a passkey, or a new token in place of the one it had, which stops
    working at once. The passkeys and the sign-ins stay."""
    token = new_token()
    account.token_hash = hash_token(token)
    account.wrapped_key = rewrap_key(account_key, token, account.id)
    await session.commit()
    return token


async def delete_token(session: AsyncSession, account: Account) -> None:
    """Take the account's token away, so that its passkeys alone open the catalog. An account
    without a passkey keeps it: the token is its only key."""
    # Under the write lock, so that a removal of the last passkey in parallel cannot leave the
    # account without a key (app/auth/passkeys.py takes it too).
    await lock_database(session)
    await session.refresh(account)
    if account.token_hash is None:
        await session.rollback()
        raise ApiError("invalid_request", "The account has no token.")
    has_passkey = await session.scalar(
        select(Passkey.id).where(Passkey.account_id == account.id).limit(1)
    )
    if has_passkey is None:
        await session.rollback()
        raise ApiError(
            "invalid_request", "The token is the only key to this catalog. Add a passkey first."
        )
    account.token_hash = None
    account.wrapped_key = None
    await session.commit()


async def delete_account(session: AsyncSession, account_id: uuid.UUID) -> None:
    """Delete the account, with every row of it through the cascades, and queue its photos, in one
    commit. The token stops working at once, and the photos go with the queue
    (app/catalog/photo_deletions.py), so a failure of the store leaves them queued, not lost."""
    queue_photo_deletion(session, account_id, None)
    await session.execute(delete(Account).where(Account.id == account_id))
    await session.commit()
