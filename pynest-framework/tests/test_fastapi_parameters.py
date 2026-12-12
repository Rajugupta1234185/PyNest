
from fastapi.testclient import TestClient

from pynest import (
    Container,
    Controller,
    Get,
    Injectable,
    Module,
    create_fastapi_app,
)


def test_path_parameter():

    @Controller("/users")
    class UserController:

        @Get("/{user_id}")
        def find_one(self, user_id: int):
            return {"id": user_id}

    @Module(controllers=[UserController])
    class UserModule:
        pass

    app = create_fastapi_app(
        Container(),
        modules=[UserModule],
    )

    with TestClient(app) as client:
        response = client.get("/users/10")

    assert response.status_code == 200
    assert response.json() == {"id": 10}


def test_query_parameters():

    @Controller("/users")
    class UserController:

        @Get("/")
        def find_all(self, limit: int = 10, offset: int = 0):
            return {
                "limit": limit,
                "offset": offset,
            }

    @Module(controllers=[UserController])
    class UserModule:
        pass

    app = create_fastapi_app(
        Container(),
        modules=[UserModule],
    )

    with TestClient(app) as client:
        response = client.get("/users/?limit=5&offset=2")

    assert response.status_code == 200
    assert response.json() == {
        "limit": 5,
        "offset": 2,
    }


def test_invalid_query_parameter_returns_422():

    @Controller("/users")
    class UserController:

        @Get("/")
        def find_all(self, limit: int = 10):
            return {"limit": limit}

    @Module(controllers=[UserController])
    class UserModule:
        pass

    app = create_fastapi_app(
        Container(),
        modules=[UserModule],
    )

    with TestClient(app) as client:
        response = client.get("/users/?limit=invalid")

    assert response.status_code == 422
