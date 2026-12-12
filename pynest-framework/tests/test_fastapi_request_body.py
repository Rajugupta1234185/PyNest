
from fastapi.testclient import TestClient
from pydantic import BaseModel

from pynest import (
    Container,
    Controller,
    Module,
    Post,
    create_fastapi_app,
)


class UserCreate(BaseModel):
    name: str
    email: str
    age: int


def test_pydantic_request_body():

    @Controller("/users")
    class UserController:

        @Post("/")
        def create(self, user: UserCreate):
            return {
                "name": user.name,
                "email": user.email,
                "age": user.age,
            }

    @Module(controllers=[UserController])
    class UserModule:
        pass

    app = create_fastapi_app(
        Container(),
        modules=[UserModule],
    )

    with TestClient(app) as client:
        response = client.post(
            "/users/",
            json={
                "name": "Alex",
                "email": "alex@example.com",
                "age": 25,
            },
        )

    assert response.status_code == 200
    assert response.json() == {
        "name": "Alex",
        "email": "alex@example.com",
        "age": 25,
    }


def test_invalid_request_body_returns_422():

    @Controller("/users")
    class UserController:

        @Post("/")
        def create(self, user: UserCreate):
            return {"name": user.name}

    @Module(controllers=[UserController])
    class UserModule:
        pass

    app = create_fastapi_app(
        Container(),
        modules=[UserModule],
    )

    with TestClient(app) as client:
        response = client.post(
            "/users/",
            json={
                "name": "Alex",
                "email": "invalid-email",
                "age": "not-a-number",
            },
        )

    assert response.status_code == 422
