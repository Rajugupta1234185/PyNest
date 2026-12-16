
import asyncio

import pytest
from fastapi.testclient import TestClient

from pynest.core.container import Container
from pynest.decorators import Controller, Get
from pynest.decorators.module import Module
from pynest.events import (
    EventEmitter,
    EventEmitterModule,
    OnEvent,
)
from pynest.events.event_discovery import EventDiscovery
from pynest.integrations.fastapi import create_fastapi_app
from pynest.scheduler import (
    Interval,
    SchedulerModule,
)


class LifecycleListener:

    def __init__(self):
        self.received = []

    @OnEvent("user.created")
    async def handle_user_created(self, payload):
        self.received.append(payload)


@Controller("/events")
class LifecycleController:

    def __init__(self, emitter: EventEmitter):
        self.emitter = emitter

    @Get("/publish")
    async def publish(self):
        await self.emitter.emit(
            "user.created",
            {"id": 456},
        )
        return {"published": True}


def create_event_module():

    @Module(
        imports=(EventEmitterModule,),
        providers=(LifecycleListener,),
        controllers=(LifecycleController,),
    )
    class AppModule:
        pass

    return AppModule


def test_event_emitter_and_scheduler_share_application_lifecycle():

    executed = asyncio.Event()

    class ScheduledTask:

        @Interval(20, name="combined-lifecycle-task")
        async def run(self):
            executed.set()

    @Module(
        imports=(EventEmitterModule, SchedulerModule),
        providers=(LifecycleListener, ScheduledTask),
        controllers=(LifecycleController,),
    )
    class AppModule:
        pass

    app = create_fastapi_app(
        container=Container(),
        modules=[AppModule],
    )

    with TestClient(app) as client:

        emitter = app.state.event_emitter
        scheduler = app.state.scheduler_service

        assert isinstance(emitter, EventEmitter)
        assert scheduler is not None
        assert scheduler.is_running is True

        assert emitter.listener_count("user.created") == 1

        response = client.get("/events/publish")

        assert response.status_code == 200
        assert response.json() == {"published": True}

        listener = app.state.module_registry.resolve(
            AppModule,
            LifecycleListener,
        )

        assert listener.received == [
            {"id": 456},
        ]

        assert emitter.listener_count("user.created") == 1

    assert emitter.listener_count("user.created") == 0
    assert scheduler.is_running is False


def test_event_listeners_are_cleaned_up_when_discovery_fails(
    monkeypatch,
):

    original_discover = EventDiscovery.discover

    async def discover_then_fail(self):
        await original_discover(self)
        raise RuntimeError(
            "Simulated event discovery failure"
        )

    monkeypatch.setattr(
        EventDiscovery,
        "discover",
        discover_then_fail,
    )

    app = create_fastapi_app(
        container=Container(),
        modules=[create_event_module()],
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated event discovery failure",
    ):
        with TestClient(app):
            pass

    emitter = app.state.event_emitter

    assert emitter is not None
    assert emitter.listener_count("user.created") == 0


def test_event_listeners_are_registered_again_after_restart():

    app = create_fastapi_app(
        container=Container(),
        modules=[create_event_module()],
    )

    for _ in range(2):

        with TestClient(app):

            emitter = app.state.event_emitter

            assert emitter is not None
            assert emitter.listener_count("user.created") == 1

        assert emitter.listener_count("user.created") == 0
