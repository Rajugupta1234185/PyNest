
import asyncio

import pytest

from pynest.health import (
    HealthCheckResult,
    HealthIndicator,
    HealthService,
    HealthStatus,
)


class HealthyIndicator(HealthIndicator):

    async def check(self):
        return HealthCheckResult(
            name="internal",
            status=HealthStatus.UP,
            details={"connected": True},
        )


class UnhealthyIndicator(HealthIndicator):

    async def check(self):
        return HealthCheckResult(
            name="internal",
            status=HealthStatus.DOWN,
            error="Connection refused",
        )


class ExceptionIndicator(HealthIndicator):

    async def check(self):
        raise RuntimeError("Unexpected failure")


class TimeoutIndicator(HealthIndicator):

    async def check(self):
        await asyncio.sleep(1)
        return HealthCheckResult(
            name="internal",
            status=HealthStatus.UP,
        )


class InvalidIndicator(HealthIndicator):

    async def check(self):
        return {"status": "up"}


def test_register_indicator():

    service = HealthService()
    service.register("database", HealthyIndicator())

    assert service.has_check("database")
    assert service.list_checks() == ("database",)


def test_duplicate_registration_is_rejected():

    service = HealthService()
    service.register("database", HealthyIndicator())

    with pytest.raises(ValueError):
        service.register("database", HealthyIndicator())


def test_invalid_indicator_is_rejected():

    service = HealthService()

    with pytest.raises(TypeError):
        service.register("database", object())


@pytest.mark.parametrize("name", ["", " ", None])
def test_invalid_check_name_is_rejected(name):

    service = HealthService()

    with pytest.raises(ValueError):
        service.register(name, HealthyIndicator())


@pytest.mark.parametrize("timeout", [0, -1, True, float("nan"), float("inf")])
def test_invalid_default_timeout_is_rejected(timeout):

    with pytest.raises(ValueError):
        HealthService(timeout=timeout)


@pytest.mark.parametrize("timeout", [0, -1, True, float("nan")])
def test_invalid_indicator_timeout_is_rejected(timeout):

    service = HealthService()

    with pytest.raises(ValueError):
        service.register(
            "database",
            HealthyIndicator(),
            timeout=timeout,
        )


def test_unregister_indicator():

    service = HealthService()
    service.register("database", HealthyIndicator())

    assert service.unregister("database") is True
    assert service.unregister("database") is False
    assert service.has_check("database") is False


@pytest.mark.asyncio
async def test_healthy_check():

    service = HealthService()
    service.register("database", HealthyIndicator())

    report = await service.check()

    assert report.is_healthy is True
    assert report.status is HealthStatus.UP
    assert len(report.checks) == 1
    assert report.checks[0].name == "database"
    assert report.checks[0].status is HealthStatus.UP


@pytest.mark.asyncio
async def test_unhealthy_check():

    service = HealthService()
    service.register("database", UnhealthyIndicator())

    report = await service.check()

    assert report.is_healthy is False
    assert report.status is HealthStatus.DOWN


@pytest.mark.asyncio
async def test_exception_does_not_crash_health_check():

    service = HealthService()
    service.register("database", ExceptionIndicator())
    service.register("redis", HealthyIndicator())

    report = await service.check()

    assert report.is_healthy is False
    assert len(report.checks) == 2

    database = next(c for c in report.checks if c.name == "database")
    redis = next(c for c in report.checks if c.name == "redis")

    assert database.status is HealthStatus.DOWN
    assert "Unexpected failure" in database.error
    assert redis.status is HealthStatus.UP


@pytest.mark.asyncio
async def test_timeout_marks_check_as_unhealthy():

    service = HealthService(timeout=0.05)
    service.register("database", TimeoutIndicator())

    report = await service.check()

    assert report.is_healthy is False
    assert report.checks[0].status is HealthStatus.DOWN
    assert "timed out" in report.checks[0].error


@pytest.mark.asyncio
async def test_per_indicator_timeout_overrides_default():

    service = HealthService(timeout=5)
    service.register(
        "database",
        TimeoutIndicator(),
        timeout=0.05,
    )

    report = await service.check()

    assert report.checks[0].status is HealthStatus.DOWN


@pytest.mark.asyncio
async def test_invalid_indicator_result_marks_check_unhealthy():

    service = HealthService()
    service.register("database", InvalidIndicator())

    report = await service.check()

    assert report.checks[0].status is HealthStatus.DOWN
    assert "HealthCheckResult" in report.checks[0].error


@pytest.mark.asyncio
async def test_checks_execute_concurrently():

    class SlowIndicator(HealthIndicator):

        async def check(self):
            await asyncio.sleep(0.1)
            return HealthCheckResult(
                name="internal",
                status=HealthStatus.UP,
            )

    service = HealthService()
    service.register("first", SlowIndicator())
    service.register("second", SlowIndicator())

    report = await service.check()

    assert report.is_healthy is True
    assert len(report.checks) == 2
    assert report.duration_ms < 180


@pytest.mark.asyncio
async def test_empty_service_is_healthy():

    service = HealthService()

    report = await service.check()

    assert report.is_healthy is True
    assert report.checks == ()


@pytest.mark.asyncio
async def test_report_to_dict():

    service = HealthService()
    service.register("database", HealthyIndicator())

    report = await service.check()
    data = report.to_dict()

    assert data["status"] == "up"
    assert data["checks"]["database"]["status"] == "up"
    assert data["checks"]["database"]["details"] == {"connected": True}
    assert data["duration_ms"] >= 0
