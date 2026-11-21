"""The instance key and the account keys that it wraps (ADR-0028, ADR-0034).

Each account has an account key, 256 random bits, which seals its content. The database holds it
once, in `accounts.wrapped_key`, sealed by a key that HKDF-SHA256 derives from ENCRYPTION_KEY and
bound to the account's row. Nothing else is sealed by the instance key, so a new one wraps one
row per account again, and no content changes.

A start checks the key against one account, and stops when it does not open. With the key before
a change in ENCRYPTION_KEY_PREVIOUS, it wraps every account key again under the new one, in one
transaction.
"""

import logging
import os
import uuid

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from pydantic import SecretStr
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import MAKE_ENCRYPTION_KEY, Settings
from app.crypto import KEY_BYTES, Key, SealError, place, unwrap_with, wrap_key
from app.db import lock_database
from app.models import Account

# The info of the derivation, which names what the derived key is for
WRAPPING_INFO = b"loot-explorer account key wrapping v1"

logger = logging.getLogger(__name__)


class InstanceKeyError(Exception):
    """The instance key is missing, or it does not open the account keys of this data. The
    server does not start."""


def wrapping_key(instance_key: SecretStr) -> Key:
    """The key that wraps the account keys, derived from an instance key."""
    # No salt and no slow derivation: the instance key is 256 random bits, and each wrapping is
    # bound to its account's row by its place.
    hkdf = HKDF(algorithm=hashes.SHA256(), length=KEY_BYTES, salt=None, info=WRAPPING_INFO)
    return Key(hkdf.derive(bytes.fromhex(instance_key.get_secret_value())))


# What a missing ENCRYPTION_KEY gets said of it after its name, here and by the start
INSTANCE_KEY_NOT_SET = (
    "is not set. It is the key that seals the data of this instance: "
    f"make one with `{MAKE_ENCRYPTION_KEY}`, set it, and keep it apart from the data."
)


def instance_wrapping_key(settings: Settings) -> Key:
    """The key that wraps the account keys, from ENCRYPTION_KEY."""
    if settings.encryption_key is None:
        raise InstanceKeyError(f"ENCRYPTION_KEY {INSTANCE_KEY_NOT_SET}")
    return wrapping_key(settings.encryption_key)


def _place(account_id: uuid.UUID) -> bytes:
    return place("accounts", "wrapped_key", account_id)


def new_account_key() -> Key:
    """A new account key: 256 random bits, which only its wrapping will hold."""
    return Key(os.urandom(KEY_BYTES))


def wrap_account_key(account_key: Key, wrapping: Key, account_id: uuid.UUID) -> bytes:
    """The account key, sealed by the instance's wrapping key, as `accounts.wrapped_key` holds
    it."""
    return wrap_key(account_key, wrapping, _place(account_id))


def unwrap_account_key(wrapping: Key, account_id: uuid.UUID, wrapped_key: bytes) -> Key:
    """The account key, which the instance's wrapping key opens."""
    return unwrap_with(wrapping, wrapped_key, _place(account_id))


def _opens(wrapping: Key, account: Account) -> bool:
    try:
        unwrap_account_key(wrapping, account.id, account.wrapped_key)
    except SealError:
        return False
    return True


async def _has_accounts(session: AsyncSession) -> bool:
    """Whether the database has the accounts' table, which a database not yet migrated lacks."""
    found = await session.execute(
        text("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'accounts'")
    )
    return found.first() is not None


async def check_instance_key(
    sessionmaker: async_sessionmaker[AsyncSession], settings: Settings
) -> None:
    """Check at a start that ENCRYPTION_KEY opens the account keys, by one account, where there is
    one, and raise InstanceKeyError when it does not. A start with ENCRYPTION_KEY_PREVIOUS whose
    account keys open with it instead wraps each of them again under ENCRYPTION_KEY, in one
    transaction under the write lock. No start seals under a second key."""
    current = instance_wrapping_key(settings)
    previous = settings.encryption_key_previous
    if not settings.database_file.exists():
        # A new data directory: nothing is sealed yet, and the migrations create the database.
        return
    async with sessionmaker() as session:
        if not await _has_accounts(session):
            return
        account = await session.scalar(select(Account).order_by(Account.created_at).limit(1))
        if account is None:
            return
        if _opens(current, account):
            if previous is not None:
                logger.warning(
                    "The account keys open with ENCRYPTION_KEY: remove ENCRYPTION_KEY_PREVIOUS."
                )
            return
        if previous is None:
            raise InstanceKeyError(
                "ENCRYPTION_KEY is not the key of this data: it opens no account key. Set the "
                "key that sealed it, or, after a change of the key, the old one in "
                "ENCRYPTION_KEY_PREVIOUS."
            )
        await rewrap_account_keys(session, current, wrapping_key(previous))


async def rewrap_account_keys(session: AsyncSession, current: Key, previous: Key) -> int:
    """Wrap every account key that opens with `previous` again under `current`, in one
    transaction, and return how many changed. An account key that opens with neither stops it,
    and nothing changes."""
    await lock_database(session)
    accounts = list(await session.scalars(select(Account)))
    changed = 0
    for account in accounts:
        if _opens(current, account):
            continue
        try:
            account_key = unwrap_account_key(previous, account.id, account.wrapped_key)
        except SealError:
            await session.rollback()
            raise InstanceKeyError(
                "Neither ENCRYPTION_KEY nor ENCRYPTION_KEY_PREVIOUS opens the account keys of "
                "this data, so nothing changed."
            ) from None
        account.wrapped_key = wrap_account_key(account_key, current, account.id)
        changed += 1
    await session.commit()
    logger.warning(
        "Wrapped %d account keys again under the new ENCRYPTION_KEY: remove "
        "ENCRYPTION_KEY_PREVIOUS.",
        changed,
    )
    return changed
