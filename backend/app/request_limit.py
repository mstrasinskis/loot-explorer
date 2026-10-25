"""The limit of the requests that call a model, per account, in a sliding minute."""

import math
import time
import uuid
from collections import deque
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request

from app.auth.dependencies import CurrentAccount
from app.errors import ApiError

WINDOW_SECONDS = 60


class RequestLimit:
    """The starts of each account's requests within the last minute. It lives in the process,
    which is exact for the one process that the image runs, and a restart forgets it."""

    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic) -> None:
        self.per_minute = per_minute
        self._clock = clock
        self._starts: dict[uuid.UUID, deque[float]] = {}

    def wait_seconds(self, account_id: uuid.UUID) -> int | None:
        """None, counting the request, while the account has room in the minute; otherwise the
        seconds until it has, with nothing counted, so that a client that keeps retrying is
        let in once the minute has passed."""
        now = self._clock()
        starts = self._starts.setdefault(account_id, deque())
        while starts and starts[0] <= now - WINDOW_SECONDS:
            starts.popleft()
        if len(starts) >= self.per_minute:
            return max(1, math.ceil(starts[0] + WINDOW_SECONDS - now))
        starts.append(now)
        return None


def get_request_limit(request: Request) -> RequestLimit:
    """The app's one limit, from `create_app()`."""
    return request.app.state.request_limit


RequestLimitDep = Annotated[RequestLimit, Depends(get_request_limit)]


async def within_request_limit(limit: RequestLimitDep, account: CurrentAccount) -> None:
    """Refuse a request of an account that has sent its limit within the minute, with 429.

    Async, so that it runs on the event loop, where no other request counts in between."""
    wait = limit.wait_seconds(account.id)
    if wait is not None:
        raise ApiError(
            "rate_limited",
            f"More than {limit.per_minute} requests that call a model in a minute. "
            f"Try again in {wait} seconds.",
            retry_after_seconds=wait,
        )
