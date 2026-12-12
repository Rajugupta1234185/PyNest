
from fastapi.testclient import TestClient
from pydantic import BaseModel

from pynest import (
    Container,
    Controller,
    Module,
    Get,
    Post,
    create_fastapi_app,
)


# Request body model
class UserCreate(BaseModel):
    name: str
    email: str
    age: int


@Controller("/items")
class ItemController:

    @Get("/{item_id}")
    def get_item(self, item_id: int, q: str = "default"):
        return {
            "item_id": item_id,
            "q": q,
        }


@Controller("/users")
class UserController:

    @Post("/")
    def create_user(self, user: UserCreate):
        return {
            "name": user.name,
            "email": user.email,
            "age": user.age,
        }


@Module(
    controllers=[ItemController, UserController],
)
class AppModule:
    pass


def create_test_app():

    return create_fastapi_app(
        Container(),
        modules=[AppModule],
    )


def test_path_parameter():

    app = create_test_app()

    with TestClient(app) as client:
        response = client.get("/items/42")

    assert response.status_code == 200
    assert response.json() == {
        "item_id": 42,
        "q": "default",
    }


def test_query_parameter():

    app = create_test_app()

    with TestClient(app) as client:
        response = client.get("/items/42?q=hello")

    assert response.status_code == 200
    assert response.json() == {
        "item_id": 42,
        "q": "hello",
    }


def test_invalid_path_parameter_returns_422():

    app = create_test_app()

    with TestClient(app) as client:
        response = client.get("/items/not-a-number")

    assert response.status_code == 422


def test_pydantic_request_body():

    app = create_test_app()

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

    app = create_test_app()

    with TestClient(app) as client:
        response = client.post(
            "/users/",
            json={
                "name": "Alex",
                "email": "alex@example.com",
                "age": "not-a-number",
            },
        )

    assert response.status_code == 422
