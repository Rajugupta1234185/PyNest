
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from pynest.health import (
    DiskHealthIndicator,
    HealthStatus,
    MemoryHealthIndicator,
)


@pytest.mark.parametrize("threshold", [-1, 101, True, float("nan")])
def test_memory_invalid_threshold(threshold):

    with pytest.raises(ValueError):
        MemoryHealthIndicator(threshold=threshold)


@pytest.mark.parametrize("threshold", [-1, 101, True, float("inf")])
def test_disk_invalid_threshold(threshold):

    with pytest.raises(ValueError):
        DiskHealthIndicator(threshold=threshold)


@pytest.mark.asyncio
async def test_memory_healthy():

    memory = SimpleNamespace(
        total=16_000,
        available=8_000,
        used=8_000,
        percent=50.0,
    )

    with patch(
        "psutil.virtual_memory",
        return_value=memory,
    ):
        indicator = MemoryHealthIndicator(threshold=90)
        result = await indicator.check()

    assert result.status is HealthStatus.UP
    assert result.details["percent"] == 50.0


@pytest.mark.asyncio
async def test_memory_unhealthy():

    memory = SimpleNamespace(
        total=16_000,
        available=1_000,
        used=15_000,
        percent=93.75,
    )

    with patch(
        "psutil.virtual_memory",
        return_value=memory,
    ):
        indicator = MemoryHealthIndicator(threshold=90)
        result = await indicator.check()

    assert result.status is HealthStatus.DOWN
    assert "exceeded" in result.error


@pytest.mark.asyncio
async def test_disk_healthy():

    usage = SimpleNamespace(
        total=1000,
        used=500,
        free=500,
    )

    with patch(
        "shutil.disk_usage",
        return_value=usage,
    ):
        indicator = DiskHealthIndicator(path=".")
        result = await indicator.check()

    assert result.status is HealthStatus.UP
    assert result.details["percent"] == 50.0


@pytest.mark.asyncio
async def test_disk_unhealthy():

    usage = SimpleNamespace(
        total=1000,
        used=950,
        free=50,
    )

    with patch(
        "shutil.disk_usage",
        return_value=usage,
    ):
        indicator = DiskHealthIndicator(
            path=".",
            threshold=90,
        )
        result = await indicator.check()

    assert result.status is HealthStatus.DOWN
    assert "exceeded" in result.error


@pytest.mark.asyncio
async def test_disk_zero_total():

    usage = SimpleNamespace(
        total=0,
        used=0,
        free=0,
    )

    with patch(
        "shutil.disk_usage",
        return_value=usage,
    ):
        result = await DiskHealthIndicator().check()

    assert result.status is HealthStatus.UP
    assert result.details["percent"] == 0.0


@pytest.mark.asyncio
async def test_disk_invalid_path():

    with patch(
        "shutil.disk_usage",
        side_effect=OSError("Path unavailable"),
    ):
        with pytest.raises(OSError):
            await DiskHealthIndicator(
                path="missing-path",
            ).check()
