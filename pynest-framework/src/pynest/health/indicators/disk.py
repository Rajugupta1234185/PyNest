
import math
import shutil

from pathlib import Path

from pynest.health.health_indicator import HealthIndicator
from pynest.health.health_result import (
    HealthCheckResult,
    HealthStatus,
)


class DiskHealthIndicator(HealthIndicator):

    def __init__(
        self,
        path: str | Path = ".",
        threshold: float = 90.0,
    ):

        if (
            isinstance(threshold, bool)
            or not isinstance(threshold, (int, float))
            or not math.isfinite(threshold)
            or not 0 <= threshold <= 100
        ):
            raise ValueError("threshold must be between 0 and 100.")

        self.path = Path(path)
        self.threshold = float(threshold)

    async def check(self) -> HealthCheckResult:

        usage = shutil.disk_usage(self.path)

        percent = (usage.used / usage.total) * 100 if usage.total else 0.0

        healthy = percent < self.threshold

        return HealthCheckResult(
            name="disk",
            status=HealthStatus.UP if healthy else HealthStatus.DOWN,
            details={
                "path": str(self.path),
                "total_bytes": usage.total,
                "used_bytes": usage.used,
                "free_bytes": usage.free,
                "percent": round(percent, 2),
                "threshold": self.threshold,
            },
            error=(
                f"Disk usage {percent:.2f}% exceeded "
                f"threshold {self.threshold}%."
                if not healthy
                else None
            ),
        )
