
from fastapi.testclient import TestClient

from pynest import (
    Container,
    Controller,
    Module,
    Get,
    UseGuards,
    Public,
    create_fastapi_app,
)

from pynest.core.guards import CanActivate


events = []


class AuthGuard(CanActivate):

    def can_activate(self, context):
        events.append("guard")
        return True


@UseGuards(AuthGuard)
@Controller("/users")
class UserController:

    @Public()
    @Get("/login")
    def login(self):
        events.append("login")
        return {"message": "public"}

    @Get("/profile")
    def profile(self):
        events.append("profile")
        return {"message": "protected"}


@Module(
    controllers=[UserController],
    providers=[AuthGuard],
)
class AppModule:
    pass


def test_public_route_skips_guards():

    events.clear()

    app = create_fastapi_app(
        Container(),
        modules=[AppModule],
    )

    with TestClient(app) as client:
        response = client.get("/users/login")

    assert response.status_code == 200

    assert response.json() == {
        "message": "public"
    }

    assert events == ["login"]


def test_protected_route_executes_guards():

    events.clear()

    app = create_fastapi_app(
        Container(),
        modules=[AppModule],
    )

    with TestClient(app) as client:
        response = client.get("/users/profile")

    assert response.status_code == 200

    assert response.json() == {
        "message": "protected"
    }

    assert events == [
        "guard",
        "profile",
    ]
