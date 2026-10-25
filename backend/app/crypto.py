"""Sealing an account's data at rest with a key that only its credentials open (ADR-0028,
ADR-0030).

The account key, 256 random bits, seals the account's data. It is stored only wrapped: sealed by
a key derived from a credential, which is derived again on each request and never stored. The
token's key wraps it in `accounts.wrapped_key`, a passkey's PRF bytes' in `passkeys.wrapped_key`,
and a sign-in's secret's in `sign_ins.wrapped_key`. A sealed value is a version byte, a random
96-bit nonce, and the AES-256-GCM ciphertext with its tag. Its associated data name the table,
the column and the row, so a value moved to another place does not open. The format and the
derivation are WebCrypto's, so a browser with the token could open the values too.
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
# The info of each credential's derivation, so that no two kinds derive the same key
TOKEN_KEY_INFO = b"minifull token key v1"
PASSKEY_KEY_INFO = b"minifull passkey key v1"
SIGN_IN_KEY_INFO = b"minifull sign-in key v1"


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


def derive_key(secret: bytes, account_id: uuid.UUID, info: bytes) -> Key:
    """HKDF-SHA256 of a credential's secret, with the account's ID as the salt and the kind of
    credential as the info: the token, a passkey's PRF bytes or a sign-in's secret."""
    # No slow derivation: each secret has at least 128 random bits, unlike a password.
    hkdf = HKDF(algorithm=hashes.SHA256(), length=KEY_BYTES, salt=account_id.bytes, info=info)
    return Key(hkdf.derive(secret))


def token_key(token: str, account_id: uuid.UUID) -> Key:
    return derive_key(token.encode(), account_id, TOKEN_KEY_INFO)


def passkey_key(prf: bytes, account_id: uuid.UUID) -> Key:
    """The key that a passkey's PRF bytes derive, which only the browser with the passkey gets."""
    return derive_key(prf, account_id, PASSKEY_KEY_INFO)


def sign_in_key(secret: str, account_id: uuid.UUID) -> Key:
    return derive_key(secret.encode(), account_id, SIGN_IN_KEY_INFO)


def wrap_key(account_key: Key, wrapping: Key, where: bytes) -> bytes:
    """The account key sealed by a credential's key at `where`, as the credential's row holds
    it."""
    return seal(wrapping, account_key._raw, where)


def unwrap_with(wrapping: Key, wrapped: bytes, where: bytes) -> Key:
    """The account key that `wrapped` holds, which only the credential's key opens."""
    return Key(unseal(wrapping, wrapped, where))


def account_key_place(account_id: uuid.UUID) -> bytes:
    return place("accounts", "wrapped_key", account_id)


def new_wrapped_key(token: str, account_id: uuid.UUID) -> bytes:
    """A new account key, sealed by the token's key, as `accounts.wrapped_key` holds it."""
    return wrap_key(
        Key(os.urandom(KEY_BYTES)), token_key(token, account_id), account_key_place(account_id)
    )


def rewrap_key(account_key: Key, token: str, account_id: uuid.UUID) -> bytes:
    """The same account key, sealed by a new token's key, as `accounts.wrapped_key` holds it
    once the token is replaced. No data changes."""
    return wrap_key(account_key, token_key(token, account_id), account_key_place(account_id))


def unwrap_key(token: str, account_id: uuid.UUID, wrapped_key: bytes) -> Key:
    """The account key, which only the account's token unwraps."""
    return unwrap_with(token_key(token, account_id), wrapped_key, account_key_place(account_id))
