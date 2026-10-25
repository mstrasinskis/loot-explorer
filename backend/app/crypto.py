"""Sealing an account's data at rest with a key that only its credentials open (ADR-0028).

The account key, 256 random bits, seals the account's data. It is stored only wrapped: sealed by
a key derived from a credential, which `app/auth/keys.py` derives again on each request and
never stores. `wrap_key()` seals it so, as the credential's row holds it, and `unwrap_with()`
opens it. A sealed value is a version byte, a random 96-bit nonce, and the AES-256-GCM
ciphertext with its tag. Its associated data name the table, the column and the row, so a value
moved to another place does not open. The format is WebCrypto's, so a browser with the key could
open the values too.
"""

import json
import os
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

VERSION = 1
KEY_BYTES = 32
NONCE_BYTES = 12


class SealError(Exception):
    """A sealed value did not open: another key, another place, a changed byte or an unknown
    version. The message says which of these it can tell, and never shows the value."""


class Key:
    """An AES-256-GCM key. Its repr hides the bytes, so a log line or a traceback never shows
    them."""

    __slots__ = ("_aead", "_raw")

    def __init__(self, raw: bytes) -> None:
        if len(raw) != KEY_BYTES:
            raise ValueError(f"A key has {KEY_BYTES} bytes.")
        self._aead = AESGCM(raw)
        # Kept for `wrap_key()` alone, which seals it under another credential's key
        self._raw = raw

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


def wrap_key(account_key: Key, wrapping: Key, where: bytes) -> bytes:
    """The account key sealed by a credential's key at `where`, as the credential's row holds
    it."""
    return seal(wrapping, account_key._raw, where)


def unwrap_with(wrapping: Key, wrapped: bytes, where: bytes) -> Key:
    """The account key that `wrapped` holds, which only the credential's key opens."""
    return Key(unseal(wrapping, wrapped, where))
