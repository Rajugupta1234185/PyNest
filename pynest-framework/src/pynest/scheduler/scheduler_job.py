
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class ScheduledJobMetadata:
    kind: Literal["interval", "timeout", "cron"]
    name: str | None
    interval_ms: int | None = None
    expression: str | None = None


SCHEDULED_JOBS_ATTRIBUTE = "__pynest_scheduled_jobs__"
