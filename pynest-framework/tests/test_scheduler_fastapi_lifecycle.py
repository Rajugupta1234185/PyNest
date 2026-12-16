
import asyncio

import pytest
from fastapi.testclient import TestClient

from pynest.core.container import Container
from pynest.decorators.module import Module
from pynest.integrations.fastapi import create_fastapi_app
from pynest.scheduler import (
    Interval,
    SchedulerModule,
    SchedulerService,
)


@pytest.mark.asyncio
async def test_scheduler_starts_and_stops_with_application():

    executed = asyncio.Event()

    class TaskService:

        @Interval(20, name="lifecycle-task")
        async def run(self):
            executed.set()

    @Module(
        imports=[SchedulerModule],
        providers=[TaskService],
    )
    class AppModule:
        pass

    app = create_fastapi_app(
        container=Container(),
        modules=[AppModule],
    )

    with TestClient(app):
        assert app.state.scheduler_service is not None
        assert app.state.scheduler_service.is_running is True

        await asyncio.wait_for(
            executed.wait(),
            timeout=1,
        )

    assert app.state.scheduler_service.is_running is False


def test_application_without_scheduler_module():

    @Module()
    class AppModule:
        pass

    app = create_fastapi_app(
        container=Container(),
        modules=[AppModule],
    )

    with TestClient(app):
        assert app.state.scheduler_service is None
        assert app.state.scheduler_discovery is None


def test_scheduler_is_stopped_when_application_closes():

    @Module(imports=[SchedulerModule])
    class AppModule:
        pass

    app = create_fastapi_app(
        container=Container(),
        modules=[AppModule],
    )

    with TestClient(app):
        scheduler = app.state.scheduler_service
        assert scheduler.is_running is True

    assert scheduler.is_running is False
