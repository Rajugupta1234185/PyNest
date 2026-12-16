
import asyncio
import inspect
import logging
from datetime import datetime, timezone

from pynest.scheduler.scheduler_registry import (
    SchedulerRegistry,
    RegisteredJob,
)


logger = logging.getLogger("pynest.scheduler")


class SchedulerService:

    def __init__(self, registry: SchedulerRegistry):
        if not isinstance(registry, SchedulerRegistry):
            raise TypeError(
                "registry must be a SchedulerRegistry instance."
            )

        self.registry = registry
        self._tasks: dict[str, asyncio.Task] = {}
        self._running = False

    @property
    def is_running(self) -> bool:
        return self._running

    async def start(self) -> None:
        if self._running:
            return

        jobs = self.registry.get_jobs()

        # Validate all jobs before creating tasks.
        for job in jobs:
            metadata = job.metadata

            if metadata.kind in ("interval", "timeout"):
                interval = metadata.interval_ms

                if (
                    isinstance(interval, bool)
                    or not isinstance(interval, int)
                    or interval <= 0
                ):
                    raise ValueError(
                        f"Invalid interval for scheduled job "
                        f"'{job.name}'."
                    )

            elif metadata.kind == "cron":
                if not isinstance(metadata.expression, str):
                    raise ValueError(
                        f"Invalid cron expression for job "
                        f"'{job.name}'."
                    )

                try:
                    from croniter import croniter
                except ImportError as exc:
                    raise RuntimeError(
                        "Cron scheduling requires croniter. "
                        'Install it with: pip install '
                        '"pynest-framework[scheduler]"'
                    ) from exc

                if not croniter.is_valid(metadata.expression):
                    raise ValueError(
                        f"Invalid cron expression for job "
                        f"'{job.name}': {metadata.expression}"
                    )

            else:
                raise ValueError(
                    f"Unsupported scheduled job type "
                    f"'{metadata.kind}' for '{job.name}'."
                )

        self._running = True

        try:
            for job in jobs:
                if job.name in self._tasks:
                    continue

                task = asyncio.create_task(
                    self._run_job(job),
                    name=f"pynest-scheduler:{job.name}",
                )

                self._tasks[job.name] = task

        except Exception:
            await self.stop()
            raise

        logger.info(
            "Scheduler started with %d job(s).",
            len(self._tasks),
        )

    async def stop(self) -> None:
        self._running = False

        tasks = tuple(self._tasks.values())

        for task in tasks:
            if not task.done():
                task.cancel()

        if tasks:
            await asyncio.gather(
                *tasks,
                return_exceptions=True,
            )

        self._tasks.clear()

        logger.info("Scheduler stopped.")

    async def _run_job(self, job: RegisteredJob) -> None:
        try:
            if job.metadata.kind == "interval":
                await self._run_interval(job)

            elif job.metadata.kind == "timeout":
                await self._run_timeout(job)

            elif job.metadata.kind == "cron":
                await self._run_cron(job)

        except asyncio.CancelledError:
            raise

        except Exception:
            logger.exception(
                "Scheduled job '%s' stopped unexpectedly.",
                job.name,
            )

    async def _run_interval(self, job: RegisteredJob) -> None:
        interval_seconds = job.metadata.interval_ms / 1000

        while self._running:
            await asyncio.sleep(interval_seconds)

            if not self._running:
                break

            await self._execute(job)

    async def _run_timeout(self, job: RegisteredJob) -> None:
        delay_seconds = job.metadata.interval_ms / 1000

        await asyncio.sleep(delay_seconds)

        if self._running:
            await self._execute(job)

    async def _run_cron(self, job: RegisteredJob) -> None:
        from croniter import croniter

        expression = job.metadata.expression

        while self._running:
            now = datetime.now(timezone.utc)

            next_run = croniter(
                expression,
                now,
            ).get_next(datetime)

            delay = max(
                0,
                (next_run - now).total_seconds(),
            )

            await asyncio.sleep(delay)

            if not self._running:
                break

            await self._execute(job)

    async def _execute(self, job: RegisteredJob) -> None:
        try:
            handler = job.handler

            if inspect.iscoroutinefunction(handler):
                await handler()
                return

            result = await asyncio.to_thread(handler)

            if inspect.isawaitable(result):
                await result

        except asyncio.CancelledError:
            raise

        except Exception:
            logger.exception(
                "Error executing scheduled job '%s'.",
                job.name,
            )
