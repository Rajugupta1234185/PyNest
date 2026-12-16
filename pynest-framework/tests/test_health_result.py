
import pytest

from pynest.health import (
    HealthCheckResult,
    HealthIndicator,
    HealthStatus,
)


def test_healthy_result():

    result = HealthCheckResult(
        name="database",
        status=HealthStatus.UP,
        details={"connected": True},
    )

    assert result.is_healthy is True
    assert result.name == "database"
    assert result.status == HealthStatus.UP


def test_unhealthy_result():

    result = HealthCheckResult(
        name="database",
        status=HealthStatus.DOWN,
        error="Connection refused",
    )

    assert result.is_healthy is False
    assert result.error == "Connection refused"


def test_default_details_are_independent():

    first = HealthCheckResult(
        name="first",
        status=HealthStatus.UP,
    )

    second = HealthCheckResult(
        name="second",
        status=HealthStatus.UP,
    )

    assert first.details == {}
    assert second.details == {}
    assert first.details is not second.details


def test_empty_name_is_rejected():

    with pytest.raises(ValueError):
        HealthCheckResult(
            name=" ",
            status=HealthStatus.UP,
        )


def test_invalid_status_is_rejected():

    with pytest.raises(TypeError):
        HealthCheckResult(
            name="database",
            status="up",
        )


def test_invalid_details_are_rejected():

    with pytest.raises(TypeError):
        HealthCheckResult(
            name="database",
            status=HealthStatus.UP,
            details=[],
        )


@pytest.mark.parametrize("duration", [-1, True, "10", float("nan")])
def test_invalid_duration_is_rejected(duration):

    with pytest.raises(ValueError):
        HealthCheckResult(
            name="database",
            status=HealthStatus.UP,
            duration_ms=duration,
        )


def test_result_is_immutable():

    result = HealthCheckResult(
        name="database",
        status=HealthStatus.UP,
    )

    with pytest.raises(AttributeError):
        result.name = "redis"


def test_health_indicator_is_abstract():

    with pytest.raises(TypeError):
        HealthIndicator()


def test_custom_health_indicator():

    class DatabaseHealthIndicator(HealthIndicator):

        async def check(self):
            return HealthCheckResult(
                name="database",
                status=HealthStatus.UP,
            )

    indicator = DatabaseHealthIndicator()

    assert isinstance(indicator, HealthIndicator)
