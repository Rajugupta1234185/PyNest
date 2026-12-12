
import pytest
from fastapi.testclient import TestClient

from pynest import (
    Body,
    Controller,
    Module,
    Post,
    Pipe,
    UsePipes,
    create_fastapi_app,
    Container,
)


# --------------------------------------------------
# Test pipe
# --------------------------------------------------

class UppercasePipe(Pipe):

    async def transform(self, value, metadata):

        if isinstance(value, str):
            return value.upper()

        return value


# --------------------------------------------------
# Multiple body parameters
# --------------------------------------------------

@Controller("/body")
class MultipleBodyController:

    @Post("/register")
    async def register(
        self,
        name: str = Body(),
        age: int = Body(),
    ):
        return {
            "name": name,
            "age": age,
        }


# --------------------------------------------------
# Optional body parameter
# --------------------------------------------------

@Controller("/optional")
class OptionalBodyController:

    @Post("/register")
    async def register(
        self,
        name: str = Body(),
        age: int = Body(default=26),
    ):
        return {
            "name": name,
            "age": age,
        }


# --------------------------------------------------
# Existing single Pydantic body
# --------------------------------------------------

from pydantic import BaseModel


class CreateUserDto(BaseModel):
    name: str
    age: int


@Controller("/single")
class SingleBodyController:

    @Post("/register")
    async def register(
        self,
        user: CreateUserDto = Body(),
    ):
        return user.model_dump()


# --------------------------------------------------
# Multiple body parameters with pipes
# --------------------------------------------------

@Controller("/pipe")
@UsePipes(UppercasePipe)
class BodyPipeController:

    @Post("/register")
    async def register(
        self,
        name: str = Body(),
        city: str = Body(),
    ):
        return {
            "name": name,
            "city": city,
        }


# --------------------------------------------------
# Modules
# --------------------------------------------------

@Module(
    controllers=[MultipleBodyController],
)
class MultipleBodyModule:
    pass


@Module(
    controllers=[OptionalBodyController],
)
class OptionalBodyModule:
    pass


@Module(
    controllers=[SingleBodyController],
)
class SingleBodyModule:
    pass


@Module(
    controllers=[BodyPipeController],
    providers=[UppercasePipe],
)
class BodyPipeModule:
    pass


# --------------------------------------------------
# Fixtures
# --------------------------------------------------

@pytest.fixture
def client():

    app = create_fastapi_app(
        container=Container(),
        modules=[
            MultipleBodyModule,
            OptionalBodyModule,
            SingleBodyModule,
            BodyPipeModule,
        ],
    )

    with TestClient(app) as test_client:
        yield test_client


# --------------------------------------------------
# Multiple body tests
# --------------------------------------------------

def test_multiple_body_parameters(client):

    response = client.post(
        "/body/register",
        json={
            "name": "Raju",
            "age": 26,
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "name": "Raju",
        "age": 26,
    }


def test_multiple_body_parameters_missing_field(client):

    response = client.post(
        "/body/register",
        json={
            "name": "Raju",
        },
    )

    assert response.status_code == 422


def test_multiple_body_parameters_invalid_type(client):

    response = client.post(
        "/body/register",
        json={
            "name": "Raju",
            "age": "invalid",
        },
    )

    assert response.status_code == 422


# --------------------------------------------------
# Optional body tests
# --------------------------------------------------

def test_optional_body_default(client):

    response = client.post(
        "/optional/register",
        json={
            "name": "Raju",
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "name": "Raju",
        "age": 26,
    }


def test_optional_body_explicit_value(client):

    response = client.post(
        "/optional/register",
        json={
            "name": "Raju",
            "age": 30,
        },
    )

    assert response.status_code == 200
    assert response.json()["age"] == 30


# --------------------------------------------------
# Single Pydantic body regression test
# --------------------------------------------------

def test_single_pydantic_body_still_works(client):

    response = client.post(
        "/single/register",
        json={
            "name": "Raju",
            "age": 26,
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "name": "Raju",
        "age": 26,
    }


# --------------------------------------------------
# Pipes with multiple body fields
# --------------------------------------------------

def test_multiple_body_parameters_with_pipes(client):

    response = client.post(
        "/pipe/register",
        json={
            "name": "raju",
            "city": "janakpur",
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "name": "RAJU",
        "city": "JANAKPUR",
    }
