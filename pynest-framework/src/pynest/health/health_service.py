
import asyncio
import inspect
import math
import time

from dataclasses import replace

from pynest.health.health_indicator import HealthIndicator
from pynest.health.health_result import (
    HealthCheckReport,
    HealthCheckResult,
    HealthStatus,
)


class HealthService:

    def __init__(self, timeout: float = 5.0):

        self._validate_timeout(timeout)

        self.timeout = timeout
        self._indicators: dict[str, tuple[HealthIndicator, float | None]] = {}

    @staticmethod
    def _validate_timeout(timeout: float) -> None:

        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not math.isfinite(timeout)
            or timeout <= 0
        ):
            raise ValueError("timeout must be a finite positive number.")

    def register(
        self,
        name: str,
        indicator: HealthIndicator,
        timeout: float | None = None,
    ) -> None:

        if not isinstance(name, str) or not name.strip():
            raise ValueError("Health check name cannot be empty.")

        if not isinstance(indicator, HealthIndicator):
            raise TypeError("indicator must implement HealthIndicator.")

        name = name.strip()

        if name in self._indicators:
            raise ValueError(
                f"Health check '{name}' is already registered."
            )

        if timeout is not None:
            self._validate_timeout(timeout)

        self._indicators[name] = (indicator, timeout)

    def unregister(self, name: str) -> bool:

        return self._indicators.pop(name, None) is not None

    def has_check(self, name: str) -> bool:

        return name in self._indicators

    def list_checks(self) -> tuple[str, ...]:

        return tuple(self._indicators.keys())

    async def _execute_check(
        self,
        name: str,
        indicator: HealthIndicator,
        timeout: float,
    ) -> HealthCheckResult:

        started_at = time.perf_counter()

        try:
            result = await asyncio.wait_for(
                indicator.check(),
                timeout=timeout,
            )

            if not isinstance(result, HealthCheckResult):
                raise TypeError(
                    f"Health indicator '{name}' must return "
                    "a HealthCheckResult."
                )

            return replace(
                result,
                name=name,
                duration_ms=(time.perf_counter() - started_at) * 1000,
            )

        except asyncio.TimeoutError:
            elapsed = (time.perf_counter() - started_at) * 1000

            return HealthCheckResult(
                name=name,
                status=HealthStatus.DOWN,
                error=f"Health check timed out after {timeout} seconds.",
                duration_ms=elapsed,
            )

        except Exception as exc:
            elapsed = (time.perf_counter() - started_at) * 1000

            return HealthCheckResult(
                name=name,
                status=HealthStatus.DOWN,
                error=f"{type(exc).__name__}: {exc}",
                duration_ms=elapsed,
            )

    async def check(self) -> HealthCheckReport:

        started_at = time.perf_counter()

        tasks = [
            self._execute_check(
                name,
                indicator,
                timeout if timeout is not None else self.timeout,
            )
            for name, (indicator, timeout) in self._indicators.items()
        ]

        results = await asyncio.gather(*tasks)

        duration_ms = (time.perf_counter() - started_at) * 1000

        return HealthCheckReport(
            checks=tuple(results),
            duration_ms=duration_ms,
        )
