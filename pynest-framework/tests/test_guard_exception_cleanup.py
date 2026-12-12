
import pytest
from fastapi.testclient import TestClient

from pynest import (
    Container,
    Controller,
    Module,
    Get,
    create_fastapi_app,
)

from pynest.core.guards import CanActivate
from pynest.decorators.guards import UseGuards
from pynest.decorators.injectable import Injectable


events = []


@Injectable(scope="request")
class ExceptionGuard(CanActivate):

    async def on_init(self):
        events.append("init")

    def can_activate(self, context):
        events.append("can_activate")
        raise RuntimeError("Guard failure")

    async def on_destroy(self):
        events.append("destroy")


@UseGuards(ExceptionGuard)
@Controller("/exception")
class ExceptionController:

    @Get("/")
    def index(self):
        events.append("handler")
        return {"message": "success"}


@Module(
    controllers=[ExceptionController],
    providers=[ExceptionGuard],
)
class AppModule:
    pass


def test_guard_exception_still_triggers_cleanup():

    events.clear()

    app = create_fastapi_app(
        Container(),
        modules=[AppModule],
    )

    with TestClient(
        app,
        raise_server_exceptions=False,
    ) as client:

        response = client.get("/exception/")

    assert response.status_code == 500

    assert events == [
        "init",
        "can_activate",
        "destroy",
    ]

    assert "handler" not in events
