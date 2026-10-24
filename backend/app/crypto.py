"""Sealing an account's data at rest with a key that only its token opens (ADR-0028).

The token key is derived from the token on each request and never stored. It unwraps the account
key, 256 random bits that `accounts.wrapped_key` holds sealed, and the account key seals the
account's data. A sealed value is a version byte, a random 96-bit nonce, and the AES-256-GCM
ciphertext with its tag. Its associated data name the table, the column and the row, so a value
moved to another place does not open. The format and the derivation are WebCrypto's, so a
browser with the token could open the values too.
"""

import json
import os
import uuid
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

VERSION = 1
KEY_BYTES = 32
NONCE_BYTES = 12
TOKEN_KEY_INFO = b"minifull token key v1"


class SealError(Exception):
    """A sealed value did not open: another key, another place, a changed byte or an unknown
    version. The message says which of these it can tell, and never shows the value."""


class Key:
    """An AES-256-GCM key. Its repr hides the bytes, so a log line or a traceback never shows
    them."""

    __slots__ = ("_aead",)

    def __init__(self, raw: bytes) -> None:
        if len(raw) != KEY_BYTES:
            raise ValueError(f"A key has {KEY_BYTES} bytes.")
        self._aead = AESGCM(raw)

    def __repr__(self) -> str:
        return "Key(<hidden>)"


def place(table: str, column: str, row_id: object) -> bytes:
    """The associated data of a value: where it is stored."""
    return f"{table}.{column}:{row_id}".encode()


def seal(key: Key, plaintext: bytes, where: bytes) -> bytes:
    nonce = os.urandom(NONCE_BYTES)
    return bytes([VERSION]) + nonce + key._aead.encrypt(nonce, plaintext, where)


def unseal(key: Key, sealed: bytes, where: bytes) -> bytes:
    if not sealed or sealed[0] != VERSION:
        raise SealError("The sealed value has an unknown version.")
    nonce, ciphertext = sealed[1 : 1 + NONCE_BYTES], sealed[1 + NONCE_BYTES :]
    try:
        return key._aead.decrypt(nonce, ciphertext, where)
    except (InvalidTag, ValueError) as error:
        raise SealError("The sealed value does not open with this key in this place.") from error


def seal_json(key: Key, value: Any, where: bytes) -> bytes:
    return seal(key, json.dumps(value, separators=(",", ":")).encode(), where)


def unseal_json(key: Key, sealed: bytes, where: bytes) -> Any:
    return json.loads(unseal(key, sealed, where))


def token_key(token: str, account_id: uuid.UUID) -> Key:
    # No slow derivation: the token has 128 random bits, unlike a password.
    hkdf = HKDF(
        algorithm=hashes.SHA256(), length=KEY_BYTES, salt=account_id.bytes, info=TOKEN_KEY_INFO
    )
    return Key(hkdf.derive(token.encode()))


def _wrapped_key_place(account_id: uuid.UUID) -> bytes:
    return place("accounts", "wrapped_key", account_id)


def new_wrapped_key(token: str, account_id: uuid.UUID) -> bytes:
    """A new account key, sealed by the token's key, as `accounts.wrapped_key` holds it."""
    return seal(token_key(token, account_id), os.urandom(KEY_BYTES), _wrapped_key_place(account_id))


def unwrap_key(token: str, account_id: uuid.UUID, wrapped_key: bytes) -> Key:
    """The account key, which only the account's token unwraps."""
    return Key(unseal(token_key(token, account_id), wrapped_key, _wrapped_key_place(account_id)))
