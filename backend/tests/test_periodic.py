"""The periodic jobs: a job runs at once and then at each interval, a failed run is logged by its
type and the job goes on, the runs stop with the app, and the app runs its jobs only with
PERIODIC_JOBS on."""

import asyncio
import logging
from collections.abc import Callable

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import Settings
from app.main import create_app
from app.periodic import PeriodicJob, running

pytestmark = pytest.mark.anyio


async def test_a_job_runs_at_once_then_at_each_interval_until_the_block_ends() -> None:
    runs = 0
    third_run = asyncio.Event()

    async def run() -> None:
        nonlocal runs
        runs += 1
        if runs == 3:
            third_run.set()

    async with running([PeriodicJob("count", 0.01, run)]):
        await asyncio.wait_for(third_run.wait(), timeout=5)

    stopped_at = runs
    await asyncio.sleep(0.05)
    assert runs == stopped_at


async def test_a_failed_run_is_logged_by_its_type_and_the_job_runs_again(
    caplog: pytest.LogCaptureFixture,
) -> None:
    runs = 0
    second_run = asyncio.Event()

    async def run() -> None:
        nonlocal runs
        runs += 1
        if runs == 1:
            raise ValueError("a message that names /photos/an-account")
        second_run.set()

    with caplog.at_level(logging.WARNING, logger="app.periodic"):
        async with running([PeriodicJob("flaky", 0.01, run)]):
            await asyncio.wait_for(second_run.wait(), timeout=5)

    assert [record.getMessage() for record in caplog.records] == [
        'periodic job {"job": "flaky", "error": "ValueError"}'
    ]


def job_tasks() -> set[str]:
    return {task.get_name() for task in asyncio.all_tasks()} & {"photo deletions"}


@pytest.mark.parametrize("enabled", [True, False])
async def test_the_app_runs_the_photo_deletions_only_with_periodic_jobs_on(
    make_settings: Callable[..., Settings],
    postgres: dict[str, str],
    db_engine: AsyncEngine,
    enabled: bool,
) -> None:
    # The test database, migrated by db_engine, whose queue holds nothing that a test committed
    app = create_app(make_settings(periodic_jobs=enabled, **postgres))

    async with app.router.lifespan_context(app):
        assert job_tasks() == ({"photo deletions"} if enabled else set())

    assert job_tasks() == set()
