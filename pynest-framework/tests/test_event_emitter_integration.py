
from fastapi.testclient import TestClient

from pynest import Container, Module, Injectable
from pynest.decorators import Controller, Get
from pynest.events import EventEmitter, EventEmitterModule, OnEvent
from pynest.integrations.fastapi import create_fastapi_app


class UserListener:

    def __init__(self):
        self.received = []

    @OnEvent("user.created")
    async def handle_user_created(self, payload):
        self.received.append(payload)


@Controller("/events")
class EventController:

    def __init__(self, emitter: EventEmitter):
        self.emitter = emitter

    @Get("/publish")
    async def publish(self):
        await self.emitter.emit(
            "user.created",
            {"id": 123},
        )

        return {"published": True}


@Module(
    imports=(EventEmitterModule,),
    providers=(UserListener,),
    controllers=(EventController,),
)
class EventAppModule:
    pass


def test_event_listeners_are_discovered_during_startup():

    container = Container()

    app = create_fastapi_app(
        container=container,
        modules=[EventAppModule],
    )

    with TestClient(app) as client:

        emitter = app.state.event_emitter

        assert isinstance(emitter, EventEmitter)

        listener = app.state.module_registry.resolve(
            EventAppModule,
            UserListener,
        )

        assert emitter.listener_count("user.created") == 1

        response = client.get("/events/publish")

        assert response.status_code == 200

        assert listener.received == [
            {"id": 123},
        ]

    assert emitter.listener_count("user.created") == 0


def test_event_emitter_is_optional():

    @Controller("/health")
    class HealthController:

        @Get("/")
        async def health(self):
            return {"status": "ok"}

    @Module(controllers=(HealthController,))
    class HealthModule:
        pass

    app = create_fastapi_app(
        container=Container(),
        modules=[HealthModule],
    )

    assert app.state.event_emitter is None
    assert app.state.event_discovery is None

    with TestClient(app) as client:
        response = client.get("/health/")

        assert response.status_code == 200
