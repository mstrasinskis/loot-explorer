"""Passwords and names, app/auth/passwords.py (ADR-0034): the Argon2id hashes, the names as the
instance compares them, and the limit of the wrong guesses per name."""

import pytest

from app.auth.passwords import (
    FIRST_WAIT_SECONDS,
    FORGET_AFTER_SECONDS,
    FORGET_FROM_NAMES,
    LONGEST_WAIT_SECONDS,
    WRONG_GUESSES,
    PasswordGuesses,
    hash_password,
    name_key,
    needs_new_hash,
    unknown_name_hash,
    verify_password,
)

pytestmark = pytest.mark.anyio


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


async def test_a_hash_is_argon2id_with_todays_parameters_and_a_salt_of_its_own() -> None:
    first = await hash_password("correct horse battery")
    second = await hash_password("correct horse battery")

    assert first.startswith("$argon2id$v=19$m=19456,t=2,p=1$")
    assert first != second
    assert await verify_password("correct horse battery", first)
    assert await verify_password("correct horse battery", second)
    assert not await verify_password("correct horse batterY", first)
    assert not needs_new_hash(first)


async def test_a_hash_that_is_no_hash_verifies_nothing() -> None:
    for stored in ("", "not a hash", "$argon2id$v=19$m=19456,t=2,p=1$AAAA$AAAA"):
        assert not await verify_password("correct horse battery", stored)


def test_a_hash_with_other_parameters_needs_a_new_one() -> None:
    for stored in (
        "$argon2id$v=19$m=19456,t=1,p=1$c2FsdA$aGFzaA",
        "$argon2id$v=19$m=65536,t=2,p=1$c2FsdA$aGFzaA",
        "$argon2i$v=19$m=19456,t=2,p=1$c2FsdA$aGFzaA",
        "",
    ):
        assert needs_new_hash(stored), stored


async def test_the_hash_of_an_unknown_name_takes_no_password() -> None:
    assert unknown_name_hash() == unknown_name_hash()
    assert not needs_new_hash(unknown_name_hash())
    assert not await verify_password("correct horse battery", unknown_name_hash())


def test_a_name_is_compared_whatever_its_case_and_its_unicode_form() -> None:
    assert name_key("Ana Lee") == name_key("ANA LEE") == "ana lee"
    assert name_key("Straße") == name_key("STRASSE")
    # The same letter, composed and decomposed
    assert name_key("Zoë") == name_key("Zoë")
    assert name_key("Ana Lee") != name_key("Ana  Lee")


def test_the_wait_doubles_with_each_wrong_password_up_to_fifteen_minutes() -> None:
    clock = Clock()
    guesses = PasswordGuesses(clock)
    for _ in range(WRONG_GUESSES):
        assert guesses.try_password("ana") is None

    waits = []
    for _ in range(6):
        wait = guesses.try_password("ana")
        assert wait is not None
        waits.append(wait)
        clock.now += wait
        assert guesses.try_password("ana") is None

    assert waits == [60, 120, 240, 480, 900, 900]
    assert waits[0] == FIRST_WAIT_SECONDS
    assert max(waits) == LONGEST_WAIT_SECONDS


def test_a_refused_try_counts_nothing_and_a_right_one_starts_again() -> None:
    clock = Clock()
    guesses = PasswordGuesses(clock)
    for _ in range(WRONG_GUESSES):
        guesses.try_password("ana")

    for _ in range(10):
        assert guesses.try_password("ana") == FIRST_WAIT_SECONDS
    clock.now += FIRST_WAIT_SECONDS
    assert guesses.try_password("ana") is None
    guesses.right("ana")

    for _ in range(WRONG_GUESSES):
        assert guesses.try_password("ana") is None
    assert guesses.try_password("ana") == FIRST_WAIT_SECONDS
    assert guesses.try_password("bo") is None


def test_old_names_are_forgotten_once_there_are_many() -> None:
    clock = Clock()
    guesses = PasswordGuesses(clock)
    for _ in range(WRONG_GUESSES):
        guesses.try_password("ana")
    for number in range(FORGET_FROM_NAMES):
        guesses.try_password(f"name {number}")
    clock.now += FORGET_AFTER_SECONDS

    # A new name's try forgets the old ones, whose waits are over.
    guesses.try_password("bo")

    assert len(guesses._names) == 1
    assert guesses.try_password("ana") is None
