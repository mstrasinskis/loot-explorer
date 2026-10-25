"""The sealed values of app/crypto.py (ADR-0028)."""

import os
import uuid

import pytest

from app.crypto import Key, SealError, place, seal, seal_json, unseal, unseal_json

ACCOUNT_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
ITEM_ID = uuid.UUID("00000000-0000-4000-8000-000000000002")
WHERE = place("items", "payload", ITEM_ID)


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
