
from dataclasses import dataclass
from collections.abc import Callable

from pynest.scheduler.scheduler_job import ScheduledJobMetadata


@dataclass
class RegisteredJob:
    name: str
    metadata: ScheduledJobMetadata
    handler: Callable


class SchedulerRegistry:

    def __init__(self):
        self._jobs: dict[str, RegisteredJob] = {}

    def add_job(
        self,
        metadata: ScheduledJobMetadata,
        handler: Callable,
    ) -> RegisteredJob:

        if not isinstance(metadata, ScheduledJobMetadata):
            raise TypeError(
                "metadata must be a ScheduledJobMetadata instance."
            )

        if not callable(handler):
            raise TypeError(
                "Scheduled job handler must be callable."
            )

        name = metadata.name

        if name is None:
            name = getattr(handler, "__qualname__", None)

        if not isinstance(name, str) or not name.strip():
            raise ValueError(
                "Scheduled job must have a valid name."
            )

        name = name.strip()

        if name in self._jobs:
            raise ValueError(
                f"Scheduled job '{name}' is already registered."
            )

        registered_job = RegisteredJob(
            name=name,
            metadata=metadata,
            handler=handler,
        )

        self._jobs[name] = registered_job

        return registered_job

    def get_job(self, name: str) -> RegisteredJob | None:
        return self._jobs.get(name)

    def get_jobs(self) -> tuple[RegisteredJob, ...]:
        return tuple(self._jobs.values())

    def remove_job(self, name: str) -> bool:
        return self._jobs.pop(name, None) is not None

    def clear(self) -> None:
        self._jobs.clear()
