
import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class HealthStatus(str, Enum):
    UP = "up"
    DOWN = "down"


@dataclass(frozen=True)
class HealthCheckResult:
    name: str
    status: HealthStatus
    details: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    duration_ms: float = 0.0

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Health check name cannot be empty.")

        if not isinstance(self.status, HealthStatus):
            raise TypeError("status must be a HealthStatus.")

        if not isinstance(self.details, dict):
            raise TypeError("details must be a dictionary.")

        if self.error is not None and not isinstance(self.error, str):
            raise TypeError("error must be a string or None.")

        if (
            isinstance(self.duration_ms, bool)
            or not isinstance(self.duration_ms, (int, float))
            or not math.isfinite(self.duration_ms)
            or self.duration_ms < 0
        ):
            raise ValueError(
                "duration_ms must be a finite, non-negative number."
            )

    @property
    def is_healthy(self) -> bool:
        return self.status is HealthStatus.UP


@dataclass(frozen=True)
class HealthCheckReport:
    checks: tuple[HealthCheckResult, ...]
    duration_ms: float

    @property
    def status(self) -> HealthStatus:
        if all(check.is_healthy for check in self.checks):
            return HealthStatus.UP
        return HealthStatus.DOWN

    @property
    def is_healthy(self) -> bool:
        return self.status is HealthStatus.UP

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "checks": {
                check.name: {
                    "status": check.status.value,
                    "details": check.details,
                    "error": check.error,
                    "duration_ms": check.duration_ms,
                }
                for check in self.checks
            },
            "duration_ms": self.duration_ms,
        }
