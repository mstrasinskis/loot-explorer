"""The keys that the credentials derive, app/auth/keys.py (ADR-0028, ADR-0030)."""

import os
import uuid

import pytest

from app.auth.keys import new_wrapped_key, token_key, unwrap_key
from app.crypto import SealError, place, seal, unseal, unseal_json

ACCOUNT_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
ITEM_ID = uuid.UUID("00000000-0000-4000-8000-000000000002")
WHERE = place("items", "payload", ITEM_ID)


def a_token() -> str:
    """A well-formed token, made at runtime, as every test's token is."""
    return "loot_" + os.urandom(16).hex()


def test_the_account_key_unwraps_with_its_token_and_its_account_alone() -> None:
    token = a_token()
    wrapped = new_wrapped_key(token, ACCOUNT_ID)
    key = unwrap_key(token, ACCOUNT_ID, wrapped)
    sealed = seal(key, b"a kettle", WHERE)

    assert unseal(unwrap_key(token, ACCOUNT_ID, wrapped), sealed, WHERE) == b"a kettle"
    with pytest.raises(SealError):
        unwrap_key(a_token(), ACCOUNT_ID, wrapped)
    with pytest.raises(SealError):
        unwrap_key(token, uuid.UUID(int=9), wrapped)


def test_every_account_gets_a_key_of_its_own() -> None:
    token = a_token()
    first, second = new_wrapped_key(token, ACCOUNT_ID), new_wrapped_key(token, ACCOUNT_ID)
    sealed = seal(unwrap_key(token, ACCOUNT_ID, first), b"a kettle", WHERE)

    with pytest.raises(SealError):
        unseal(unwrap_key(token, ACCOUNT_ID, second), sealed, WHERE)


def test_the_token_key_depends_on_the_token_and_the_account() -> None:
    token = a_token()
    sealed = seal(token_key(token, ACCOUNT_ID), b"a kettle", WHERE)

    assert unseal(token_key(token, ACCOUNT_ID), sealed, WHERE) == b"a kettle"
    with pytest.raises(SealError):
        unseal(token_key(a_token(), ACCOUNT_ID), sealed, WHERE)
    with pytest.raises(SealError):
        unseal(token_key(token, ITEM_ID), sealed, WHERE)


def test_values_that_webcrypto_sealed_open_here() -> None:
    """WebCrypto in Node derived the token key with HKDF-SHA256, sealed an account key of 32
    bytes 0x11 with it under a nonce of 12 bytes 0x21, and sealed a payload with the account key
    under a nonce of 12 bytes 0x31, so a browser with the token could open what the server
    seals."""
    token = "loot_" + "ab" * 16
    wrapped = bytes.fromhex(
        "012121212121212121212121213f12612f8612f667b742958f279ea3caf9a902ad2fc39b1c04a2d6fcdbdac508"
        "d10b9024c353ece2a6bbcb9367279f1c"
    )
    value = bytes.fromhex(
        "01313131313131313131313131d8f3588dba5ec4379d77f1f0eb9727e7805bb12d3ef8b9e7e404b0bde031dced"
        "d7"
    )

    key = unwrap_key(token, ACCOUNT_ID, wrapped)

    assert unseal_json(key, value, WHERE) == {"name": "Kettle"}
    assert unseal(key, seal(key, b"a kettle", WHERE), WHERE) == b"a kettle"
