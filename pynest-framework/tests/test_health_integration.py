
from fastapi.testclient import TestClient

from pynest.core.container import Container
from pynest.decorators.module import Module
from pynest.health import (
    HealthCheckResult,
    HealthIndicator,
    HealthModule,
    HealthService,
    HealthStatus,
)
from pynest.integrations.fastapi import create_fastapi_app


class HealthyIndicator(HealthIndicator):

    async def check(self):
        return HealthCheckResult(
            name="database",
            status=HealthStatus.UP,
            details={"connection": "available"},
        )


class UnhealthyIndicator(HealthIndicator):

    async def check(self):
        return HealthCheckResult(
            name="database",
            status=HealthStatus.DOWN,
            error="Database unavailable",
        )


@Module(
    imports=[HealthModule],
    providers=[HealthyIndicator],
)
class HealthyAppModule:
    pass


@Module(
    imports=[HealthModule],
    providers=[UnhealthyIndicator],
)
class UnhealthyAppModule:
    pass


def test_health_endpoint_returns_200_when_healthy():

    container = Container()

    app = create_fastapi_app(
        container=container,
        modules=[HealthyAppModule],
    )

    with TestClient(app) as client:

        health_service = app.state.health_service

        health_service.register(
            "database",
            HealthyIndicator(),
        )

        response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "up"
    assert response.json()["checks"]["database"]["status"] == "up"


def test_health_endpoint_returns_503_when_unhealthy():

    container = Container()

    app = create_fastapi_app(
        container=container,
        modules=[UnhealthyAppModule],
    )

    with TestClient(app) as client:

        health_service = app.state.health_service

        health_service.register(
            "database",
            UnhealthyIndicator(),
        )

        response = client.get("/health")

    assert response.status_code == 503
    assert response.json()["status"] == "down"


def test_health_endpoint_is_not_registered_without_health_module():

    container = Container()

    app = create_fastapi_app(
        container=container,
        modules=[],
    )

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 404
