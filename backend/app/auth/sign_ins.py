"""Sign-ins: a device's credential, which a passkey opens and which expires (ADR-0030).

A sign-in's secret has the token's format and travels as the token does, in the Bearer header of
every request. The database holds its SHA-256 digest and the account key sealed by a key derived
from it, so an expired or deleted sign-in opens nothing, and a leak from a device loses a sign-in,
not the account.
"""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.keys import sign_in_key
from app.auth.tokens import hash_token, new_token
from app.crypto import Key, place, unwrap_with, wrap_key
from app.models import Account, SignIn

# How long a sign-in lasts, and so how often the passkey prompt comes back on a device
SIGN_IN_DAYS = 30


def _wrapped_key_place(sign_in_id: uuid.UUID) -> bytes:
    return place("sign_ins", "wrapped_key", sign_in_id)


def create_sign_in(
    session: AsyncSession, account_id: uuid.UUID, account_key: Key, now: datetime
) -> tuple[SignIn, str]:
    """Add a sign-in of the account to the session, and return it with its secret, which the
    database never holds."""
    secret, sign_in_id = new_token(), uuid.uuid4()
    sign_in = SignIn(
        id=sign_in_id,
        account_id=account_id,
        secret_hash=hash_token(secret),
        wrapped_key=wrap_key(
            account_key, sign_in_key(secret, account_id), _wrapped_key_place(sign_in_id)
        ),
        created_at=now,
        expires_at=now + timedelta(days=SIGN_IN_DAYS),
    )
    session.add(sign_in)
    return sign_in, secret


async def find_sign_in(
    session: AsyncSession, secret: str, now: datetime
) -> tuple[SignIn, Account] | None:
    """The sign-in that `secret` belongs to, with its account, unless it has expired."""
    row = (
        await session.execute(
            select(SignIn, Account)
            .join(Account, Account.id == SignIn.account_id)
            .where(SignIn.secret_hash == hash_token(secret), SignIn.expires_at > now)
        )
    ).first()
    return None if row is None else (row[0], row[1])


def unwrap_sign_in_key(secret: str, sign_in: SignIn) -> Key:
    """The account key, which only the sign-in's secret unwraps."""
    return unwrap_with(
        sign_in_key(secret, sign_in.account_id), sign_in.wrapped_key, _wrapped_key_place(sign_in.id)
    )


async def delete_sign_in(session: AsyncSession, sign_in_id: uuid.UUID) -> None:
    await session.execute(delete(SignIn).where(SignIn.id == sign_in_id))


async def delete_sign_ins(session: AsyncSession, account_id: uuid.UUID) -> None:
    """End every sign-in of the account: sign out everywhere."""
    await session.execute(delete(SignIn).where(SignIn.account_id == account_id))


async def delete_expired_sign_ins(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> None:
    await session.execute(
        delete(SignIn).where(SignIn.account_id == account_id, SignIn.expires_at <= now)
    )
