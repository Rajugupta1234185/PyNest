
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
class LifecycleGuard(CanActivate):

    async def on_init(self):
        events.append("init")

    def can_activate(self, context):
        events.append("can_activate")
        return True

    async def on_destroy(self):
        events.append("destroy")


@UseGuards(LifecycleGuard)
@Controller("/lifecycle")
class LifecycleController:

    @Get("/")
    def index(self):
        events.append("handler")
        return {"message": "success"}


@Module(
    controllers=[LifecycleController],
    providers=[LifecycleGuard],
)
class AppModule:
    pass


def test_guard_lifecycle_hooks_execute_in_correct_order():

    events.clear()

    app = create_fastapi_app(
        Container(),
        modules=[AppModule],
    )

    with TestClient(app) as client:
        response = client.get("/lifecycle/")

    assert response.status_code == 200

    assert response.json() == {
        "message": "success"
    }

    assert events == [
        "init",
        "can_activate",
        "handler",
        "destroy",
    ]
