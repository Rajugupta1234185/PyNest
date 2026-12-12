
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


events = []


class FirstGuard(CanActivate):

    def can_activate(self, context):
        events.append("first")
        return True


class SecondGuard(CanActivate):

    def can_activate(self, context):
        events.append("second")
        return False


class ThirdGuard(CanActivate):

    def can_activate(self, context):
        events.append("third")
        return True


@UseGuards(FirstGuard, SecondGuard, ThirdGuard)
@Controller("/multiple")
class MultipleGuardController:

    @Get("/")
    def index(self):
        events.append("handler")
        return {"message": "success"}


@Module(
    controllers=[MultipleGuardController],
    providers=[
        FirstGuard,
        SecondGuard,
        ThirdGuard,
    ],
)
class AppModule:
    pass


def test_guards_stop_after_first_denial():

    events.clear()

    app = create_fastapi_app(
        Container(),
        modules=[AppModule],
    )

    with TestClient(app) as client:
        response = client.get("/multiple/")

    assert response.status_code == 403

    assert events == [
        "first",
        "second",
    ]

    assert "third" not in events
    assert "handler" not in events
