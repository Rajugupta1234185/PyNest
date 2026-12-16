
import asyncio

import pytest

from pynest.scheduler import (
    Cron,
    Interval,
    SchedulerRegistry,
    Timeout,
)
from pynest.scheduler.scheduler_service import SchedulerService
from pynest.scheduler.scheduler_job import (
    SCHEDULED_JOBS_ATTRIBUTE,
)


def register(registry, handler):
    for metadata in getattr(handler, SCHEDULED_JOBS_ATTRIBUTE, ()):
        registry.add_job(metadata, handler)


@pytest.mark.asyncio
async def test_interval_job_executes_repeatedly():
    registry = SchedulerRegistry()
    calls = 0
    reached = asyncio.Event()

    @Interval(20, name="repeated")
    async def job():
        nonlocal calls
        calls += 1
        if calls >= 2:
            reached.set()

    register(registry, job)

    service = SchedulerService(registry)
    await service.start()

    try:
        await asyncio.wait_for(reached.wait(), timeout=1)
        assert calls >= 2
    finally:
        await service.stop()


@pytest.mark.asyncio
async def test_timeout_job_executes_once():
    registry = SchedulerRegistry()
    calls = 0
    completed = asyncio.Event()

    @Timeout(20, name="one-shot")
    async def job():
        nonlocal calls
        calls += 1
        completed.set()

    register(registry, job)

    service = SchedulerService(registry)
    await service.start()

    try:
        await asyncio.wait_for(completed.wait(), timeout=1)
        await asyncio.sleep(0.05)
        assert calls == 1
    finally:
        await service.stop()


@pytest.mark.asyncio
async def test_sync_handler_executes():
    registry = SchedulerRegistry()
    completed = asyncio.Event()

    @Timeout(10, name="sync")
    def job():
        completed.set()

    register(registry, job)

    service = SchedulerService(registry)
    await service.start()

    try:
        await asyncio.wait_for(completed.wait(), timeout=1)
    finally:
        await service.stop()


@pytest.mark.asyncio
async def test_async_handler_executes():
    registry = SchedulerRegistry()
    completed = asyncio.Event()

    @Timeout(10, name="async")
    async def job():
        completed.set()

    register(registry, job)

    service = SchedulerService(registry)
    await service.start()

    try:
        await asyncio.wait_for(completed.wait(), timeout=1)
    finally:
        await service.stop()


@pytest.mark.asyncio
async def test_failing_job_does_not_stop_other_jobs():
    registry = SchedulerRegistry()
    successful_job_ran = asyncio.Event()

    @Interval(10, name="failing")
    async def failing_job():
        raise RuntimeError("Expected test failure")

    @Timeout(30, name="successful")
    async def successful_job():
        successful_job_ran.set()

    register(registry, failing_job)
    register(registry, successful_job)

    service = SchedulerService(registry)
    await service.start()

    try:
        await asyncio.wait_for(successful_job_ran.wait(), timeout=1)
        assert service.is_running is True
    finally:
        await service.stop()


@pytest.mark.asyncio
async def test_stop_cancels_interval_jobs():
    registry = SchedulerRegistry()
    calls = 0

    @Interval(10, name="repeated")
    async def job():
        nonlocal calls
        calls += 1

    register(registry, job)

    service = SchedulerService(registry)
    await service.start()
    await asyncio.sleep(0.04)

    await service.stop()
    calls_after_stop = calls

    await asyncio.sleep(0.05)

    assert calls == calls_after_stop
    assert service.is_running is False


@pytest.mark.asyncio
async def test_start_is_idempotent():
    registry = SchedulerRegistry()
    calls = 0

    @Interval(10, name="repeated")
    async def job():
        nonlocal calls
        calls += 1

    register(registry, job)

    service = SchedulerService(registry)

    await service.start()
    first_task_count = len(service._tasks)

    await service.start()

    assert len(service._tasks) == first_task_count

    await service.stop()


@pytest.mark.asyncio
async def test_stop_is_idempotent():
    service = SchedulerService(SchedulerRegistry())

    await service.start()
    await service.stop()
    await service.stop()

    assert service.is_running is False


@pytest.mark.asyncio
async def test_empty_registry_can_start_and_stop():
    service = SchedulerService(SchedulerRegistry())

    await service.start()

    assert service.is_running is True

    await service.stop()

    assert service.is_running is False


@pytest.mark.asyncio
async def test_invalid_cron_expression_is_rejected_on_start():
    registry = SchedulerRegistry()

    @Cron("not-a-cron", name="invalid")
    async def job():
        pass

    register(registry, job)

    service = SchedulerService(registry)

    with pytest.raises(ValueError, match="cron"):
        await service.start()

    assert service.is_running is False
    assert service._tasks == {}


@pytest.mark.asyncio
async def test_cron_job_is_scheduled():
    registry = SchedulerRegistry()

    @Cron("* * * * *", name="every-minute")
    async def job():
        pass

    register(registry, job)

    service = SchedulerService(registry)
    await service.start()

    try:
        assert "every-minute" in service._tasks
        assert not service._tasks["every-minute"].done()
    finally:
        await service.stop()
