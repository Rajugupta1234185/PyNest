
from collections.abc import Callable

from pynest.scheduler.scheduler_job import (
    ScheduledJobMetadata,
    SCHEDULED_JOBS_ATTRIBUTE,
)


def _validate_name(name: str | None, kind: str) -> str | None:
    if name is None:
        return None

    if not isinstance(name, str) or not name.strip():
        raise ValueError(
            "Scheduled job name must be a non-empty string."
        )

    return name.strip()


def _validate_interval(interval_ms: int) -> None:
    if (
        isinstance(interval_ms, bool)
        or not isinstance(interval_ms, int)
        or interval_ms <= 0
    ):
        raise ValueError(
            "Scheduled job interval must be a positive integer "
            "in milliseconds."
        )


def _scheduled_job(metadata: ScheduledJobMetadata):
    def decorator(handler: Callable):
        if not callable(handler):
            raise TypeError(
                "Scheduled job target must be callable."
            )

        existing = tuple(
            getattr(handler, SCHEDULED_JOBS_ATTRIBUTE, ())
        )

        setattr(
            handler,
            SCHEDULED_JOBS_ATTRIBUTE,
            (*existing, metadata),
        )

        return handler

    return decorator


def Interval(interval_ms: int, *, name: str | None = None):
    _validate_interval(interval_ms)

    return _scheduled_job(
        ScheduledJobMetadata(
            kind="interval",
            name=_validate_name(name, "interval"),
            interval_ms=interval_ms,
        )
    )


def Timeout(delay_ms: int, *, name: str | None = None):
    _validate_interval(delay_ms)

    return _scheduled_job(
        ScheduledJobMetadata(
            kind="timeout",
            name=_validate_name(name, "timeout"),
            interval_ms=delay_ms,
        )
    )


def Cron(expression: str, *, name: str | None = None):
    if not isinstance(expression, str) or not expression.strip():
        raise ValueError(
            "Cron expression must be a non-empty string."
        )

    return _scheduled_job(
        ScheduledJobMetadata(
            kind="cron",
            name=_validate_name(name, "cron"),
            expression=expression.strip(),
        )
    )
