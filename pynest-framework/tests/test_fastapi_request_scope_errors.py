
from fastapi import HTTPException
from fastapi.testclient import TestClient

from pynest import (
    Container,
    Controller,
    Module,
    Get,
    create_fastapi_app,
)
from pynest.decorators.injectable import Injectable


events = []


@Injectable(scope="request")
class RequestService:

    def __init__(self):
        self.instance_id = id(self)

    async def on_init(self):
        events.append(("init", self.instance_id))

    async def on_destroy(self):
        events.append(("destroy", self.instance_id))


@Controller("/errors")
class ErrorController:

    def __init__(self, service: RequestService):
        self.service = service

    @Get("/")
    async def trigger_error(self):
        raise HTTPException(
            status_code=400,
            detail="Intentional test error",
        )


@Module(
    controllers=[ErrorController],
    providers=[RequestService],
)
class AppModule:
    pass


def test_request_scope_cleanup_when_endpoint_raises_exception():

    events.clear()

    app = create_fastapi_app(
        Container(),
        modules=[AppModule],
    )

    with TestClient(app) as client:
        response = client.get("/errors/")

    # The endpoint should return the expected HTTP error.
    assert response.status_code == 400
    assert response.json()["detail"] == "Intentional test error"

    # The request-scoped service must still be initialized.
    initialized = [
        event[1]
        for event in events
        if event[0] == "init"
    ]

    assert len(initialized) == 1

    # Its destroy hook must run even though the endpoint failed.
    destroyed = [
        event[1]
        for event in events
        if event[0] == "destroy"
    ]

    assert len(destroyed) == 1
    assert destroyed[0] == initialized[0]
