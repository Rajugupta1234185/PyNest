
import pytest

from pynest.scheduler import (
    Cron,
    Interval,
    Timeout,
    ScheduledJobMetadata,
)
from pynest.scheduler.scheduler_job import (
    SCHEDULED_JOBS_ATTRIBUTE,
)


def get_metadata(handler):
    return getattr(handler, SCHEDULED_JOBS_ATTRIBUTE)


def test_interval_decorator_registers_metadata():
    @Interval(5000, name="heartbeat")
    def heartbeat():
        pass

    metadata, = get_metadata(heartbeat)

    assert metadata == ScheduledJobMetadata(
        kind="interval",
        name="heartbeat",
        interval_ms=5000,
    )


def test_timeout_decorator_registers_metadata():
    @Timeout(2000, name="startup")
    def startup():
        pass

    metadata, = get_metadata(startup)

    assert metadata.kind == "timeout"
    assert metadata.name == "startup"
    assert metadata.interval_ms == 2000


def test_cron_decorator_registers_metadata():
    @Cron("*/5 * * * *", name="cleanup")
    def cleanup():
        pass

    metadata, = get_metadata(cleanup)

    assert metadata.kind == "cron"
    assert metadata.name == "cleanup"
    assert metadata.expression == "*/5 * * * *"


def test_multiple_decorators_preserve_metadata():
    @Interval(1000, name="fast")
    @Timeout(3000, name="delayed")
    def task():
        pass

    metadata = get_metadata(task)

    assert len(metadata) == 2
    assert {item.name for item in metadata} == {
        "fast",
        "delayed",
    }


@pytest.mark.parametrize(
    "value",
    [0, -1, True, False, 1.5, "1000", None],
)
def test_interval_rejects_invalid_values(value):
    with pytest.raises(ValueError):
        Interval(value)


@pytest.mark.parametrize(
    "value",
    [0, -1, True, False, 1.5, "1000", None],
)
def test_timeout_rejects_invalid_values(value):
    with pytest.raises(ValueError):
        Timeout(value)


@pytest.mark.parametrize(
    "value",
    ["", "   ", None, 123],
)
def test_cron_rejects_empty_or_invalid_expression(value):
    with pytest.raises(ValueError):
        Cron(value)


@pytest.mark.parametrize(
    "decorator",
    [
        lambda: Interval(1000, name=""),
        lambda: Interval(1000, name="  "),
        lambda: Timeout(1000, name=""),
        lambda: Cron("* * * * *", name=""),
    ],
)
def test_decorators_reject_invalid_names(decorator):
    with pytest.raises(ValueError):
        decorator()
