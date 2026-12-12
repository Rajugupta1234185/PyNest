
from fastapi.testclient import TestClient

from pynest import (
    Container,
    Controller,
    Get,
    Module,
    create_fastapi_app,
)


def test_async_controller_handler():

    @Controller("/users")
    class UserController:

        @Get("/")
        async def find_all(self):
            return ["Alice", "Bob"]

    @Module(controllers=[UserController])
    class UserModule:
        pass

    app = create_fastapi_app(
        Container(),
        modules=[UserModule],
    )

    with TestClient(app) as client:
        response = client.get("/users/")

    assert response.status_code == 200
    assert response.json() == ["Alice", "Bob"]


def test_sync_and_async_handlers_together():

    @Controller("/users")
    class UserController:

        @Get("/")
        def find_all(self):
            return ["Alice"]

        @Get("/async")
        async def find_all_async(self):
            return ["Bob"]

    @Module(controllers=[UserController])
    class UserModule:
        pass

    app = create_fastapi_app(
        Container(),
        modules=[UserModule],
    )

    with TestClient(app) as client:
        sync_response = client.get("/users/")
        async_response = client.get("/users/async")

    assert sync_response.json() == ["Alice"]
    assert async_response.json() == ["Bob"]
