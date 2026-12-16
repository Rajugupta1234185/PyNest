
import pytest

from pynest.scheduler import Interval
from pynest.scheduler.scheduler_job import ScheduledJobMetadata
from pynest.scheduler.scheduler_registry import (
    RegisteredJob,
    SchedulerRegistry,
)


def create_metadata(name="heartbeat"):
    return ScheduledJobMetadata(
        kind="interval",
        name=name,
        interval_ms=1000,
    )


def heartbeat():
    pass


def test_add_job():
    registry = SchedulerRegistry()

    job = registry.add_job(create_metadata(), heartbeat)

    assert isinstance(job, RegisteredJob)
    assert job.name == "heartbeat"
    assert job.metadata.interval_ms == 1000
    assert job.handler is heartbeat


def test_add_job_without_explicit_name_uses_qualified_name():
    registry = SchedulerRegistry()

    @Interval(1000)
    def cleanup():
        pass

    metadata = getattr(cleanup, "__pynest_scheduled_jobs__")[0]

    job = registry.add_job(metadata, cleanup)

    assert job.name == cleanup.__qualname__


def test_duplicate_job_name_is_rejected():
    registry = SchedulerRegistry()

    registry.add_job(create_metadata(), heartbeat)

    with pytest.raises(ValueError, match="already registered"):
        registry.add_job(create_metadata(), heartbeat)


def test_get_job():
    registry = SchedulerRegistry()
    registry.add_job(create_metadata(), heartbeat)

    job = registry.get_job("heartbeat")

    assert job is not None
    assert job.handler is heartbeat


def test_get_unknown_job_returns_none():
    registry = SchedulerRegistry()

    assert registry.get_job("missing") is None


def test_get_jobs_returns_all_registered_jobs():
    registry = SchedulerRegistry()

    first = create_metadata("first")
    second = create_metadata("second")

    registry.add_job(first, heartbeat)
    registry.add_job(second, heartbeat)

    jobs = registry.get_jobs()

    assert isinstance(jobs, tuple)
    assert len(jobs) == 2
    assert jobs[0].name == "first"
    assert jobs[1].name == "second"


def test_remove_job():
    registry = SchedulerRegistry()
    registry.add_job(create_metadata(), heartbeat)

    removed = registry.remove_job("heartbeat")

    assert removed is True
    assert registry.get_job("heartbeat") is None


def test_remove_unknown_job_returns_false():
    registry = SchedulerRegistry()

    assert registry.remove_job("missing") is False


def test_clear_removes_all_jobs():
    registry = SchedulerRegistry()

    registry.add_job(create_metadata("first"), heartbeat)
    registry.add_job(create_metadata("second"), heartbeat)

    registry.clear()

    assert registry.get_jobs() == ()


@pytest.mark.parametrize(
    "metadata, handler",
    [
        (None, heartbeat),
        (create_metadata(), None),
        (create_metadata(), "not callable"),
    ],
)
def test_add_job_rejects_invalid_arguments(metadata, handler):
    registry = SchedulerRegistry()

    with pytest.raises((TypeError, ValueError)):
        registry.add_job(metadata, handler)


def test_add_job_rejects_empty_explicit_name():
    registry = SchedulerRegistry()

    metadata = create_metadata("   ")

    with pytest.raises(ValueError, match="name"):
        registry.add_job(metadata, heartbeat)
