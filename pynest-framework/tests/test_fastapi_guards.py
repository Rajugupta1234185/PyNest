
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


class AuthService:

    def is_authenticated(self):
        return True


class AuthGuard(CanActivate):

    def __init__(self, auth_service: AuthService):
        self.auth_service = auth_service

    def can_activate(self, context):
        return self.auth_service.is_authenticated()


class DenyGuard(CanActivate):

    def can_activate(self, context):
        return False


class ControllerGuard(CanActivate):

    def can_activate(self, context):
        events.append("controller")
        return True


class RouteGuard(CanActivate):

    def can_activate(self, context):
        events.append("route")
        return False


@UseGuards(AuthGuard)
@Controller("/protected")
class ProtectedController:

    @Get("/")
    def profile(self):
        return {"message": "Protected profile"}


@Controller("/denied")
class DeniedController:

    @Get("/")
    @UseGuards(DenyGuard)
    def profile(self):
        return {"message": "Should not execute"}


@UseGuards(ControllerGuard)
@Controller("/order")
class OrderController:

    @Get("/")
    @UseGuards(RouteGuard)
    def profile(self):
        return {"message": "Should not execute"}


@Module(
    controllers=[
        ProtectedController,
        DeniedController,
        OrderController,
    ],
    providers=[AuthService],
)
class AppModule:
    pass


def create_test_client():
    app = create_fastapi_app(
        Container(),
        modules=[AppModule],
    )
    return TestClient(app)


def test_controller_guard_allows_request():

    with create_test_client() as client:
        response = client.get("/protected/")

    assert response.status_code == 200
    assert response.json() == {
        "message": "Protected profile"
    }


def test_route_guard_denies_request():

    with create_test_client() as client:
        response = client.get("/denied/")

    assert response.status_code == 403
    assert response.json()["detail"] == "Forbidden"


def test_controller_guard_runs_before_route_guard():

    events.clear()

    with create_test_client() as client:
        response = client.get("/order/")

    assert response.status_code == 403
    assert events == ["controller", "route"]
