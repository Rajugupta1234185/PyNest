
from fastapi.testclient import TestClient

from pynest import (
    Container,
    Controller,
    Get,
    Injectable,
    Module,
    create_fastapi_app,
)


def test_fastapi_registers_controller_routes():

    @Injectable()
    class UserService:

        def find_all(self):
            return ["Alice", "Bob"]

    @Controller("/users")
    class UserController:

        def __init__(self, service: UserService):
            self.service = service

        @Get("/")
        def find_all(self):
            return self.service.find_all()

    @Module(
        providers=[UserService],
        controllers=[UserController],
    )
    class UserModule:
        pass

    app = create_fastapi_app(
        container=Container(),
        modules=[UserModule],
    )

    with TestClient(app) as client:
        response = client.get("/users/")

    assert response.status_code == 200
    assert response.json() == ["Alice", "Bob"]
