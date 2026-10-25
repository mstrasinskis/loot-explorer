"""The keys that the credentials derive, and the account key that each seals (ADR-0028,
ADR-0030).

Each credential derives a key of its own from its secret, with the account's ID as the salt, and
the account key is stored sealed by it: the token's key in `accounts.wrapped_key`, a passkey's
PRF bytes' in `passkeys.wrapped_key`, and a sign-in's secret's in `sign_ins.wrapped_key`. The
derivation is WebCrypto's, so a browser with the token could open the values too.
"""

import os
import uuid

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.crypto import KEY_BYTES, Key, place, unwrap_with, wrap_key

# The info of each credential's derivation, so that no two kinds derive the same key
TOKEN_KEY_INFO = b"minifull token key v1"
PASSKEY_KEY_INFO = b"minifull passkey key v1"
SIGN_IN_KEY_INFO = b"minifull sign-in key v1"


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


def account_key_place(account_id: uuid.UUID) -> bytes:
    return place("accounts", "wrapped_key", account_id)


def new_account_key() -> Key:
    """A new account key: 256 random bits, which only its wrappings will hold."""
    return Key(os.urandom(KEY_BYTES))


def new_wrapped_key(token: str, account_id: uuid.UUID) -> bytes:
    """A new account key, sealed by the token's key, as `accounts.wrapped_key` holds it."""
    return wrap_key(new_account_key(), token_key(token, account_id), account_key_place(account_id))


def rewrap_key(account_key: Key, token: str, account_id: uuid.UUID) -> bytes:
    """The same account key, sealed by a new token's key, as `accounts.wrapped_key` holds it
    once the token is replaced. No data changes."""
    return wrap_key(account_key, token_key(token, account_id), account_key_place(account_id))


def unwrap_key(token: str, account_id: uuid.UUID, wrapped_key: bytes) -> Key:
    """The account key, which only the account's token unwraps."""
    return unwrap_with(token_key(token, account_id), wrapped_key, account_key_place(account_id))
