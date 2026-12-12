"""One-time codes (ADR-0043): sixteen characters of Crockford's base32, 80 bits, which bring in a
device that reaches no passkey of the account. The device takes the account's name and the code,
makes a passkey of its own and is signed in (`passkeys.sign_in_with_code()`).

Settings gives one for a new device, which a passkey of the account confirms, lives ten minutes
and ends no sign-in. Whoever runs the instance prints one as a recovery code,
`python -m app.auth.recovery_code NAME`, which lives an hour and ends every other sign-in of the
account when it is used. An account has one code at a time, stored only as its SHA-256: a new
code replaces its last.
"""

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.names import name_key
from app.models import Account, OneTimeCode

# Crockford's base32, without I, L, O and U, so that a code copied by hand is not misread
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
CODE_LENGTH = 16
GROUP_LENGTH = 4
RECOVERY_CODE_SECONDS = 3600
DEVICE_CODE_SECONDS = 600

# What a person may type in place of a character, by Crockford's rules: I and L for 1, O for 0
_READ_AS = str.maketrans("ILO", "110")


def new_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


def show_code(code: str) -> str:
    """The code in four groups, as a person reads it."""
    return "-".join(
        code[start : start + GROUP_LENGTH] for start in range(0, CODE_LENGTH, GROUP_LENGTH)
    )


def read_code(typed: str) -> str | None:
    """The code that `typed` holds, in either case and with or without the spaces and hyphens
    between its groups, I and L read as 1 and O as 0, or None for what cannot be a code."""
    code = "".join(typed.split()).replace("-", "").upper().translate(_READ_AS)
    if len(code) != CODE_LENGTH or any(character not in ALPHABET for character in code):
        return None
    return code


def code_hash(code: str) -> bytes:
    return hashlib.sha256(code.encode()).digest()


async def _set_code(
    session: AsyncSession, account_id: uuid.UUID, expires_at: datetime, *, recovery: bool
) -> str:
    """Make a code for the account, in place of its last code, commit, and return it. The
    database keeps only its hash."""
    code = new_code()
    values = {"code_hash": code_hash(code), "expires_at": expires_at, "recovery": recovery}
    await session.execute(
        insert(OneTimeCode)
        .values(account_id=account_id, **values)
        .on_conflict_do_update(index_elements=[OneTimeCode.account_id], set_=values)
    )
    await session.commit()
    return code


async def set_recovery_code(session: AsyncSession, account_id: uuid.UUID, now: datetime) -> str:
    """A recovery code for the account, which whoever runs the instance prints."""
    expires_at = now + timedelta(seconds=RECOVERY_CODE_SECONDS)
    return await _set_code(session, account_id, expires_at, recovery=True)


async def set_device_code(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> tuple[str, datetime]:
    """A code for a new device, which Settings shows, with its expiry."""
    expires_at = now + timedelta(seconds=DEVICE_CODE_SECONDS)
    return await _set_code(session, account_id, expires_at, recovery=False), expires_at


async def find_code(
    session: AsyncSession, name: str, typed: str, now: datetime
) -> tuple[Account, bytes] | None:
    """The account of `name`, whatever its case, with the hash of its code, when `typed` is that
    code and it has not expired. None otherwise, whatever the reason, so that nothing tells an
    unknown name from a wrong or expired code."""
    code = read_code(typed)
    row = (
        await session.execute(
            select(Account, OneTimeCode.code_hash)
            .join(OneTimeCode, OneTimeCode.account_id == Account.id)
            .where(Account.name_key == name_key(name), OneTimeCode.expires_at > now)
        )
    ).first()
    if row is None or code is None:
        return None
    account, stored = row
    if not hmac.compare_digest(stored, code_hash(code)):
        return None
    return account, stored


async def spend_code(
    session: AsyncSession, account_id: uuid.UUID, stored: bytes, now: datetime
) -> bool | None:
    """Spend the account's code if it is still the one of the hash `stored` and has not expired,
    in the session's transaction, which the caller commits, and return whether it was a recovery
    code. None for a code spent, replaced or expired meanwhile."""
    spent = await session.execute(
        delete(OneTimeCode)
        .where(
            OneTimeCode.account_id == account_id,
            OneTimeCode.code_hash == stored,
            OneTimeCode.expires_at > now,
        )
        .returning(OneTimeCode.recovery)
    )
    row = spent.first()
    return None if row is None else row[0]
