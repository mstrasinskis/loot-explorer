"""Passwords and names: their bounds, the Argon2id hashes of the passwords in threads of their
own, the limit of the wrong guesses per name (ADR-0034), and the cap of the sign-ins with a
password that the instance checks at once."""

import asyncio
import math
import os
import re
import time
import unicodedata
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from cryptography.exceptions import InvalidKey
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

MIN_NAME_LENGTH = 3
MAX_NAME_LENGTH = 40
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128

# Argon2id at 19 MiB, two passes and one lane, OWASP's first choice, about 25 ms on the author's
# machine. A hash with other parameters is replaced at its next sign-in.
MEMORY_KIB = 19 * 1024
ITERATIONS = 2
LANES = 1
SALT_BYTES = 16
HASH_BYTES = 32

_PARAMETERS = re.compile(r"^\$argon2id\$v=19\$m=(\d+),t=(\d+),p=(\d+)\$")

# The wrong passwords in a row for a name after which the next ones are refused, the first
# refusal's length, which doubles with each further wrong password, and its longest
WRONG_GUESSES = 5
FIRST_WAIT_SECONDS = 60
LONGEST_WAIT_SECONDS = 15 * 60
# A name whose last wrong password is older than this is forgotten
FORGET_AFTER_SECONDS = 60 * 60
# The names whose count is kept at most: beyond it, the one whose last wrong password is the
# oldest is forgotten, so that a flood of names takes a bounded memory, about 25 MiB
MOST_NAMES = 100_000

# Argon2id runs in two threads of its own: a flood of sign-ins takes none of the threads that the
# app's other `to_thread` calls share, and the hashes computed at once hold 38 MiB at most.
HASH_THREADS = 2
_hash_threads = ThreadPoolExecutor(HASH_THREADS, thread_name_prefix="argon2id")

# The sign-ins with a password that the instance checks at once, waiting for a hash thread or in
# one. The next get 429 at once and may try again after a second, so that a flood queues no more
# hashes than these.
SIGN_IN_CHECKS = 4
SIGN_IN_RETRY_SECONDS = 1


def name_key(name: str) -> str:
    """The name as the instance compares it, whatever its case: `Ana` and `ana` are one name."""
    return unicodedata.normalize("NFKC", name).casefold()


def _hash(password: str) -> str:
    kdf = Argon2id(
        salt=os.urandom(SALT_BYTES),
        length=HASH_BYTES,
        iterations=ITERATIONS,
        lanes=LANES,
        memory_cost=MEMORY_KIB,
    )
    return kdf.derive_phc_encoded(password.encode())


def _verify(password: str, password_hash: str) -> bool:
    try:
        Argon2id.verify_phc_encoded(password.encode(), password_hash)
    except (InvalidKey, ValueError):
        return False
    return True


async def _in_hash_thread[T](operation: Callable[[], T]) -> T:
    return await asyncio.get_running_loop().run_in_executor(_hash_threads, operation)


async def hash_password(password: str) -> str:
    """The password's Argon2id hash, a PHC string with a salt of its own, made in a hash thread,
    so that the event loop serves other requests meanwhile."""
    return await _in_hash_thread(lambda: _hash(password))


async def verify_password(password: str, password_hash: str) -> bool:
    """Whether `password` is the one that `password_hash` was made from, checked in a hash
    thread."""
    return await _in_hash_thread(lambda: _verify(password, password_hash))


_unknown_name_hash: str | None = None


async def unknown_name_hash() -> str:
    """A hash that no request's password matches, which a sign-in with an unknown name checks,
    so that it takes the same work as one with a wrong password. It is made once, in a hash
    thread, by the app's start."""
    global _unknown_name_hash
    if _unknown_name_hash is None:
        made = await _in_hash_thread(lambda: _hash(os.urandom(32).hex()))
        # Two first calls at once may each make one; the first kept serves every later call.
        if _unknown_name_hash is None:
            _unknown_name_hash = made
    return _unknown_name_hash


def needs_new_hash(password_hash: str) -> bool:
    """Whether the hash was made with other parameters than today's."""
    found = _PARAMETERS.match(password_hash)
    return found is None or tuple(int(group) for group in found.groups()) != (
        MEMORY_KIB,
        ITERATIONS,
        LANES,
    )


@dataclass(slots=True)
class _Guesses:
    wrong: int = 0
    refused_until: float = 0.0
    last: float = 0.0


class PasswordGuesses:
    """The wrong passwords in a row for each name, which the sign-in with a password and the
    confirmations count. After five, the next ones are refused for a minute, and for twice as
    long after each further one, up to fifteen minutes, until a right password. It lives in the
    process, as the request limit does, and a restart forgets it.

    The counts are kept in the order of their last wrong password, so that forgetting takes from
    the old end, in a time that does not grow with the names: a name whose last wrong password
    is an hour old, and, once `most_names` are kept, the oldest one for a new name. A guesser
    gets a name's count forgotten early only by a flood of that many other names, which the cap
    of the sign-ins checked at once paces (docs/security-review.md, O-10)."""

    def __init__(
        self, clock: Callable[[], float] = time.monotonic, most_names: int = MOST_NAMES
    ) -> None:
        self._clock = clock
        self._most_names = most_names
        self._names: OrderedDict[str, _Guesses] = OrderedDict()

    def try_password(self, key: str) -> int | None:
        """The seconds until the name takes a password again, with nothing counted, or None, with
        this password counted as wrong until `right()` says otherwise: counted before the check,
        so that guesses sent at once cannot pass the limit together."""
        now = self._clock()
        guesses = self._names.get(key)
        if guesses is not None and guesses.refused_until > now:
            return max(1, math.ceil(guesses.refused_until - now))
        self._forget_old(now)
        guesses = self._names.get(key)
        if guesses is None:
            if len(self._names) >= self._most_names:
                self._names.popitem(last=False)
            guesses = self._names[key] = _Guesses()
        else:
            self._names.move_to_end(key)
        guesses.wrong += 1
        guesses.last = now
        if guesses.wrong >= WRONG_GUESSES:
            wait = FIRST_WAIT_SECONDS * 2 ** min(guesses.wrong - WRONG_GUESSES, 10)
            guesses.refused_until = now + min(wait, LONGEST_WAIT_SECONDS)
        return None

    def right(self, key: str) -> None:
        """A right password: the name's count starts again."""
        self._names.pop(key, None)

    def _forget_old(self, now: float) -> None:
        # A wait ends at most fifteen minutes after the wrong password that set it, so no name an
        # hour old is refused.
        while self._names:
            oldest = next(iter(self._names.values()))
            if oldest.last > now - FORGET_AFTER_SECONDS:
                return
            self._names.popitem(last=False)


class SignInChecks:
    """The sign-ins with a password that the instance checks at once: at most `limit`, and the
    next are refused before their name's count, so that a flood queues no more hashes and
    counts no guess that was never checked."""

    def __init__(self, limit: int = SIGN_IN_CHECKS) -> None:
        self._limit = limit
        self._checking = 0

    def admit(self) -> bool:
        """Whether a sign-in's check may start now. Each admitted one ends with `done()`."""
        if self._checking >= self._limit:
            return False
        self._checking += 1
        return True

    def done(self) -> None:
        self._checking -= 1
