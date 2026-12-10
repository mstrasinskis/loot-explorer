"""Sign-ins: a device's credential, which the password or a passkey opens and which expires
(ADR-0034).

A sign-in's secret is `loot_` and 128 random bits, and travels in the browser's HttpOnly cookie
(app/auth/cookie.py), or in the Bearer header of a script's request. The database holds its
SHA-256 digest, so an expired or deleted sign-in opens nothing, and a leak from a device loses a
sign-in, not the password.
"""

import uuid
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.tokens import hash_token, new_token
from app.models import Account, SignIn

# How long a sign-in lasts, and so how often a device asks for the password or a passkey again
SIGN_IN_DAYS = 30

SignedInBy = Literal["password", "passkey"]


def create_sign_in(
    session: AsyncSession, account_id: uuid.UUID, signed_in_by: SignedInBy, now: datetime
) -> tuple[SignIn, str]:
    """Add a sign-in of the account to the session, and return it with its secret, which the
    database never holds."""
    secret = new_token()
    sign_in = SignIn(
        id=uuid.uuid4(),
        account_id=account_id,
        secret_hash=hash_token(secret),
        signed_in_by=signed_in_by,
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


async def delete_sign_in(session: AsyncSession, sign_in_id: uuid.UUID) -> None:
    await session.execute(delete(SignIn).where(SignIn.id == sign_in_id))


async def delete_sign_ins(
    session: AsyncSession, account_id: uuid.UUID, *, keep: uuid.UUID | None = None
) -> None:
    """End every sign-in of the account, but `keep`: sign out everywhere, or everywhere else."""
    condition = [SignIn.account_id == account_id]
    if keep is not None:
        condition.append(SignIn.id != keep)
    await session.execute(delete(SignIn).where(*condition))


async def delete_expired_sign_ins(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> None:
    await session.execute(
        delete(SignIn).where(SignIn.account_id == account_id, SignIn.expires_at <= now)
    )
