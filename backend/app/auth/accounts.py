"""Accounts (ADR-0043): a name and the passkeys that sign it in. The rules of sign-up, finding an
account by a sign-in's secret or by its name, its chats' mode, and its deletion. The creation,
which makes the account's first passkey, is a passkey ceremony, in `passkeys.create_account()`.

`uv run python -m app.auth.accounts` lists the instance's accounts, each name with its creation
date, for whoever runs the instance.
"""

import asyncio
import hashlib
import hmac
import sys
import uuid
from dataclasses import dataclass
from datetime import datetime

from pydantic import SecretStr
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.names import name_key
from app.auth.sign_ins import find_sign_in
from app.auth.tokens import is_well_formed
from app.catalog.photos import PhotoStore, discard_account_photos
from app.config import Settings
from app.errors import ApiError
from app.models import Account, SignIn


@dataclass(frozen=True)
class Credential:
    """The sign-in that a request's Bearer secret or cookie opened, with its account."""

    account: Account
    sign_in: SignIn


def signup_password_matches(signup_password: SecretStr, given: str | None) -> bool:
    """Whether `given` is the instance's sign-up password."""
    if given is None:
        return False
    # Digests of equal length, so that the comparison takes as long for any guess.
    return hmac.compare_digest(
        hashlib.sha256(given.encode()).digest(),
        hashlib.sha256(signup_password.get_secret_value().encode()).digest(),
    )


async def check_signup(session: AsyncSession, settings: Settings, matched: bool) -> None:
    """The rules of sign-up (ADR-0033): with a sign-up password, a creation sent it, the first
    one too, which `matched` says; without one, the instance takes its first catalog and no
    other."""
    if settings.signup_password is not None:
        if not matched:
            raise ApiError("invalid_signup_password", "The options took no sign-up password.")
        return
    count = await session.scalar(select(func.count()).select_from(Account))
    if count:
        raise ApiError("signup_closed", "This instance takes no new catalogs.")


def add_account(
    session: AsyncSession, name: str, now: datetime, account_id: uuid.UUID | None = None
) -> Account:
    """Add an account to the session, under `account_id` or a new ID, and return it. The caller
    commits, and a name that is taken fails the commit."""
    account = Account(
        id=account_id or uuid.uuid4(),
        name=name,
        name_key=name_key(name),
        created_at=now,
    )
    session.add(account)
    return account


async def name_is_taken(session: AsyncSession, name: str) -> bool:
    found = await session.scalar(select(Account.id).where(Account.name_key == name_key(name)))
    return found is not None


async def find_credential(session: AsyncSession, secret: str, now: datetime) -> Credential | None:
    """The sign-in that `secret` opens, with its account, unless it has expired. A malformed
    secret is rejected without a query."""
    if not is_well_formed(secret):
        return None
    found = await find_sign_in(session, secret, now)
    return None if found is None else Credential(found[1], found[0])


async def find_account(session: AsyncSession, name: str) -> Account | None:
    """The account of the name, whatever its case."""
    return await session.scalar(select(Account).where(Account.name_key == name_key(name)))


async def set_chat_mode(session: AsyncSession, account_id: uuid.UUID, mode: str) -> None:
    """Store the mode of the account's chats, which picks their model (ADR-0038)."""
    await session.execute(update(Account).where(Account.id == account_id).values(chat_mode=mode))
    await session.commit()


async def delete_account(session: AsyncSession, photos: PhotoStore, account_id: uuid.UUID) -> None:
    """Delete the account, with every row of it through the cascades, in one commit, then its
    photos' folder. Its sign-ins stop working at once."""
    await session.execute(delete(Account).where(Account.id == account_id))
    await session.commit()
    await discard_account_photos(photos, account_id)


async def list_accounts(session: AsyncSession) -> list[tuple[str, datetime]]:
    """Every account's name with its creation time, oldest first."""
    rows = await session.execute(
        select(Account.name, Account.created_at).order_by(Account.created_at)
    )
    return [(name, created_at) for name, created_at in rows]


async def main() -> int:
    from app.commands import open_command

    async with open_command() as command, command.session() as session:
        accounts = await list_accounts(session)
    if not accounts:
        print("The instance has no accounts.", file=sys.stderr)
    for name, created_at in accounts:
        print(f"{created_at.date().isoformat()}  {name}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
