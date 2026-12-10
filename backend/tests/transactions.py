"""The tests' watch for a transaction that the app left open while it called out.

It lives in a module of its own, which is imported under one name: pytest imports conftest.py
apart from the `tests.conftest` that the tests import, and each of the two would have a watch.
"""

from sqlalchemy import QueuePool
from sqlalchemy.ext.asyncio import AsyncEngine


class TransactionWatch:
    """What the app's database connections were doing whenever the app called out, to a provider
    or to a scripted model: no transaction stays open during such a call, because it would keep
    the database's one write lock, or a pooled connection, for the whole call.

    The `api` fixture sets the app's engine, and fails the test for any call in `open`."""

    def __init__(self) -> None:
        self.engine: AsyncEngine | None = None
        self.open: list[str] = []

    def check(self, call: str) -> None:
        if self.engine is None:
            return
        pool = self.engine.pool
        assert isinstance(pool, QueuePool)
        # A session gives its connection back to the pool as its transaction ends.
        if pool.checkedout() > 0:
            self.open.append(call)


transactions = TransactionWatch()
