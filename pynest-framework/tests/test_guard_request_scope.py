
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
guard_service_ids = []


@Injectable(scope="request")
class AuthService:

    def __init__(self):
        self.instance_id = id(self)

    async def on_init(self):
        events.append(("init", self.instance_id))

    async def on_destroy(self):
        events.append(("destroy", self.instance_id))


class AuthGuard(CanActivate):

    def __init__(self, auth_service: AuthService):
        self.auth_service = auth_service

    def can_activate(self, context):
        guard_service_ids.append(
            self.auth_service.instance_id
        )

        return True


@UseGuards(AuthGuard)
@Controller("/protected")
class ProtectedController:

    def __init__(self, auth_service: AuthService):
        self.auth_service = auth_service

    @Get("/")
    def profile(self):
        return {
            "controller_service_id": self.auth_service.instance_id,
        }


@Module(
    controllers=[ProtectedController],
    providers=[AuthService],
)
class AppModule:
    pass


def test_guard_and_controller_share_request_scoped_dependency():

    events.clear()
    guard_service_ids.clear()

    app = create_fastapi_app(
        Container(),
        modules=[AppModule],
    )

    with TestClient(app) as client:
        response = client.get("/protected/")

    # Request should succeed.
    assert response.status_code == 200

    controller_service_id = (
        response.json()["controller_service_id"]
    )

    # Guard should have received one service instance.
    assert len(guard_service_ids) == 1

    # Guard and controller must share the same instance.
    assert guard_service_ids[0] == controller_service_id

    # Service should initialize exactly once.
    initialized = [
        event[1]
        for event in events
        if event[0] == "init"
    ]

    assert len(initialized) == 1

    # Service should be destroyed exactly once.
    destroyed = [
        event[1]
        for event in events
        if event[0] == "destroy"
    ]

    assert len(destroyed) == 1

    # Both lifecycle hooks must belong to the same instance.
    assert initialized[0] == destroyed[0]
