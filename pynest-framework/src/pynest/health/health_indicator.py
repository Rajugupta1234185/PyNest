
from abc import ABC, abstractmethod

from pynest.health.health_result import HealthCheckResult


class HealthIndicator(ABC):

    @abstractmethod
    async def check(self) -> HealthCheckResult:
        """
        Execute the health check.

        Implementations must return a HealthCheckResult.
        """
        raise NotImplementedError
