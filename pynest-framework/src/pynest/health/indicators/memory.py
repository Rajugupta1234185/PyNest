
import math

from pynest.health.health_indicator import HealthIndicator
from pynest.health.health_result import (
    HealthCheckResult,
    HealthStatus,
)


class MemoryHealthIndicator(HealthIndicator):

    def __init__(self, threshold: float = 90.0):

        if (
            isinstance(threshold, bool)
            or not isinstance(threshold, (int, float))
            or not math.isfinite(threshold)
            or not 0 <= threshold <= 100
        ):
            raise ValueError("threshold must be between 0 and 100.")

        self.threshold = float(threshold)

    async def check(self) -> HealthCheckResult:

        try:
            import psutil
        except ImportError as exc:
            raise RuntimeError(
                "MemoryHealthIndicator requires psutil. "
                "Install it with: pip install psutil"
            ) from exc

        memory = psutil.virtual_memory()

        percent = float(memory.percent)

        healthy = percent < self.threshold

        return HealthCheckResult(
            name="memory",
            status=HealthStatus.UP if healthy else HealthStatus.DOWN,
            details={
                "total_bytes": memory.total,
                "available_bytes": memory.available,
                "used_bytes": memory.used,
                "percent": percent,
                "threshold": self.threshold,
            },
            error=(
                f"Memory usage {percent}% exceeded "
                f"threshold {self.threshold}%."
                if not healthy
                else None
            ),
        )
