"""The keys and the sealed values of app/crypto.py (ADR-0028)."""

import os
import uuid

import pytest

from app.crypto import (
    Key,
    SealError,
    new_wrapped_key,
    place,
    seal,
    seal_json,
    token_key,
    unseal,
    unseal_json,
    unwrap_key,
)

ACCOUNT_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
ITEM_ID = uuid.UUID("00000000-0000-4000-8000-000000000002")
WHERE = place("items", "payload", ITEM_ID)


def a_token() -> str:
    """A well-formed token, made at runtime, as every test's token is."""
    return "loot_" + os.urandom(16).hex()


def a_key() -> Key:
    return Key(os.urandom(32))


def test_a_sealed_value_opens_with_its_key_in_its_place() -> None:
    key = a_key()

    assert unseal(key, seal(key, b"a kettle", WHERE), WHERE) == b"a kettle"
    assert unseal(key, seal(key, b"", WHERE), WHERE) == b""
    assert unseal_json(key, seal_json(key, {"name": "Kettle", "colors": []}, WHERE), WHERE) == {
        "name": "Kettle",
        "colors": [],
    }


def test_a_sealed_value_is_a_version_a_nonce_and_the_ciphertext_with_its_tag() -> None:
    key = a_key()

    first, second = seal(key, b"a kettle", WHERE), seal(key, b"a kettle", WHERE)

    assert first[0] == 1
    assert len(first) == 1 + 12 + len(b"a kettle") + 16
    # A random nonce each time, so equal values do not look equal.
    assert first != second


@pytest.mark.parametrize(
    "other_place",
    [
        place("items", "payload", uuid.UUID(int=3)),
        place("items", "thumbnail", ITEM_ID),
        place("notes", "payload", ITEM_ID),
    ],
)
def test_a_sealed_value_does_not_open_in_another_place(other_place: bytes) -> None:
    key = a_key()

    with pytest.raises(SealError):
        unseal(key, seal(key, b"a kettle", WHERE), other_place)


def test_a_sealed_value_does_not_open_with_another_key() -> None:
    with pytest.raises(SealError):
        unseal(a_key(), seal(a_key(), b"a kettle", WHERE), WHERE)


@pytest.mark.parametrize("index", [1, 13, -1])
def test_a_changed_byte_is_refused(index: int) -> None:
    key = a_key()
    sealed = bytearray(seal(key, b"a kettle", WHERE))
    sealed[index] ^= 1

    with pytest.raises(SealError):
        unseal(key, bytes(sealed), WHERE)


@pytest.mark.parametrize("sealed", [b"", bytes([2]) + bytes(40), bytes([1]) + bytes(5)])
def test_an_unknown_version_or_a_truncated_value_is_refused(sealed: bytes) -> None:
    with pytest.raises(SealError):
        unseal(a_key(), sealed, WHERE)


def test_a_key_hides_its_bytes() -> None:
    raw = os.urandom(32)

    assert raw.hex() not in repr(Key(raw))
    assert repr(Key(raw)) == "Key(<hidden>)"
    with pytest.raises(ValueError):
        Key(raw[:16])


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
