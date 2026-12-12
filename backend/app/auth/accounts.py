"""Accounts with a name and a password (ADR-0034): creating them under the rules of sign-up,
finding them by a sign-in's secret, the sign-in with the password, the confirmation by the
current password, a new password, the reset of a forgotten one, and deleting them.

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
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.names import name_key
from app.auth.passwords import (
    SIGN_IN_RETRY_SECONDS,
    PasswordGuesses,
    SignInChecks,
    hash_password,
    needs_new_hash,
    unknown_name_hash,
    verify_password,
)
from app.auth.sign_ins import (
    create_sign_in,
    delete_expired_sign_ins,
    delete_sign_ins,
    find_sign_in,
)
from app.auth.tokens import is_well_formed
from app.catalog.photos import PhotoStore, discard_account_photos
from app.config import Settings
from app.db import lock_database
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


def _too_many_guesses(wait: int) -> ApiError:
    return ApiError(
        "rate_limited",
        f"Too many wrong passwords for this name. Try again in {wait} seconds.",
        retry_after_seconds=wait,
    )


async def _check_signup(session: AsyncSession, settings: Settings, given: str | None) -> None:
    """The rules of sign-up (ADR-0033): with a sign-up password, a creation sends it, the first
    one too; without one, the instance takes its first catalog and no other."""
    if settings.signup_password is not None:
        if not signup_password_matches(settings.signup_password, given):
            message = (
                "Send the sign-up password." if given is None else "The sign-up password is wrong."
            )
            raise ApiError("invalid_signup_password", message)
        return
    count = await session.scalar(select(func.count()).select_from(Account))
    if count:
        raise ApiError("signup_closed", "This instance takes no new catalogs.")


def add_account(session: AsyncSession, name: str, password_hash: str, now: datetime) -> Account:
    """Add an account to the session, and return it. The caller commits, and a name that is
    taken fails the commit."""
    account = Account(
        id=uuid.uuid4(),
        name=name,
        name_key=name_key(name),
        password_hash=password_hash,
        created_at=now,
    )
    session.add(account)
    return account


async def name_is_taken(session: AsyncSession, name: str) -> bool:
    found = await session.scalar(select(Account.id).where(Account.name_key == name_key(name)))
    return found is not None


async def create_account(
    session: AsyncSession,
    settings: Settings,
    name: str,
    password: str,
    signup_password: str | None,
    now: datetime,
) -> tuple[SignIn, str]:
    """Create an account with a sign-in of the device, under the rules of sign-up, and return the
    sign-in with its secret. A name that is taken is refused with 409."""
    # The rules first, and then the hash, outside the write lock, which the creation then takes
    # to check them again: the count and the creation are one transaction, so that no two
    # requests are both the first catalog.
    await _check_signup(session, settings, signup_password)
    await session.commit()
    password_hash = await hash_password(password)
    await lock_database(session)
    try:
        await _check_signup(session, settings, signup_password)
        if await name_is_taken(session, name):
            raise ApiError("name_taken", "This name is taken.")
    except ApiError:
        await session.rollback()
        raise
    account = add_account(session, name, password_hash, now)
    sign_in, secret = create_sign_in(session, account.id, "password", now)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError("name_taken", "This name is taken.") from None
    return sign_in, secret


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


async def sign_in_with_password(
    session: AsyncSession,
    guesses: PasswordGuesses,
    checks: SignInChecks,
    name: str,
    password: str,
    now: datetime,
) -> tuple[SignIn, str]:
    """Open a sign-in of the device with the name and the password, and return it with its
    secret. An unknown name and a wrong password get the same 401 after the same work, the
    guesses of a name are limited, and so are the sign-ins that the instance checks at once: one
    beyond them gets 429 before its name's count, so that it counts as no guess."""
    if not checks.admit():
        raise ApiError(
            "rate_limited",
            "The server is checking other sign-ins. Try again in a second.",
            retry_after_seconds=SIGN_IN_RETRY_SECONDS,
        )
    try:
        key = name_key(name)
        wait = guesses.try_password(key)
        if wait is not None:
            raise _too_many_guesses(wait)
        account = await find_account(session, name)
        # Ends the read, so that no connection waits for the hash.
        await session.commit()
        password_hash = await unknown_name_hash() if account is None else account.password_hash
        right = await verify_password(password, password_hash)
    finally:
        checks.done()
    if not right or account is None:
        raise ApiError("unauthorized", "The name or the password is wrong.")
    guesses.right(key)
    if needs_new_hash(password_hash):
        new_hash = await hash_password(password)
        # Only over the hash that was checked: a password changed meanwhile stays.
        await session.execute(
            update(Account)
            .where(Account.id == account.id, Account.password_hash == password_hash)
            .values(password_hash=new_hash)
            .execution_options(synchronize_session=False)
        )
    await delete_expired_sign_ins(session, account.id, now)
    sign_in, secret = create_sign_in(session, account.id, "password", now)
    await session.commit()
    return sign_in, secret


async def confirm_password(
    guesses: PasswordGuesses, account: Account, password: str | None
) -> None:
    """The check of the current password, which a new password, a passkey's adding and removal
    and the catalog's deletion carry, whichever way the sign-in opened: 403 `invalid_password`
    without it or with a wrong one. The wrong ones count against the name's limit, so that a
    leaked sign-in cannot guess the password either."""
    if password is None:
        raise ApiError("invalid_password", "Send the current password.")
    key = account.name_key
    wait = guesses.try_password(key)
    if wait is not None:
        raise _too_many_guesses(wait)
    if not await verify_password(password, account.password_hash):
        raise ApiError("invalid_password", "The password is wrong.")
    guesses.right(key)


async def set_password(
    session: AsyncSession, account_id: uuid.UUID, password_hash: str, *, keep: uuid.UUID | None
) -> None:
    """Store a new password's hash, and end every sign-in of the account but `keep`."""
    account = await session.get(Account, account_id)
    if account is None:
        raise ApiError("not_found", "No such account.")
    account.password_hash = password_hash
    await delete_sign_ins(session, account_id, keep=keep)
    await session.commit()


async def reset_password(
    session: AsyncSession,
    guesses: PasswordGuesses,
    account_id: uuid.UUID,
    password_hash: str,
    now: datetime,
) -> tuple[SignIn, str]:
    """Store the hash of a new password in place of a forgotten one, once a passkey of the
    account confirmed it (ADR-0042): end every sign-in of the account, open one of this device,
    and let the name take passwords again. 401 if the account is gone meanwhile."""
    account = await session.get(Account, account_id)
    if account is None:
        raise ApiError("unauthorized", "The passkey's account is gone.")
    account.password_hash = password_hash
    await delete_sign_ins(session, account_id)
    opened, secret = create_sign_in(session, account_id, "passkey", now)
    await session.commit()
    guesses.right(account.name_key)
    return opened, secret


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
