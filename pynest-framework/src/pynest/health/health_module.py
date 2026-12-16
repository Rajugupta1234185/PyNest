
from pynest.decorators.module import Module, Provider

from pynest.health.health_service import HealthService


def create_health_service() -> HealthService:
    return HealthService(timeout=5.0)


@Module(
    providers=[
        Provider(
            provide=HealthService,
            use_factory=create_health_service,
            inject=(),
        ),
    ],
    exports=[
        HealthService,
    ],
)
class HealthModule:
    """
    Provides application-wide health-check capabilities.

    Import HealthModule into your root application module
    to enable health checks.
    """
