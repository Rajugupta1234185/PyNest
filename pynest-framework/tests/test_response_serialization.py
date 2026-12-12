
import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from pynest import (
    Container,
    Controller,
    Get,
    Module,
    Serialize,
    create_fastapi_app,
)


# --------------------------------------------------
# Response DTOs
# --------------------------------------------------

class UserResponseDto(BaseModel):
    id: int
    name: str
    email: str


class UserAliasResponseDto(BaseModel):
    id: int
    name: str = Field(serialization_alias="userName")


class AddressResponseDto(BaseModel):
    city: str
    country: str


class ProfileResponseDto(BaseModel):
    id: int
    name: str
    address: AddressResponseDto


# --------------------------------------------------
# Controller
# --------------------------------------------------

@Controller("/serialization")
class SerializationController:

    @Serialize(UserResponseDto)
    @Get("/profile")
    async def get_profile(self):
        return {
            "id": 1,
            "name": "Raju",
            "email": "raju@example.com",
            "password_hash": "secret",
            "internal_id": 999,
        }

    @Serialize(UserAliasResponseDto)
    @Get("/alias")
    async def get_alias(self):
        return {
            "id": 1,
            "name": "Raju",
        }

    @Serialize(ProfileResponseDto)
    @Get("/nested")
    async def get_nested(self):
        return {
            "id": 1,
            "name": "Raju",
            "address": {
                "city": "Janakpur",
                "country": "Nepal",
                "internal_code": "XYZ",
            },
            "password": "secret",
        }

    @Serialize(list[UserResponseDto])
    @Get("/users")
    async def get_users(self):
        return [
            {
                "id": 1,
                "name": "Raju",
                "email": "raju@example.com",
                "password": "secret",
            },
            {
                "id": 2,
                "name": "Alex",
                "email": "alex@example.com",
                "password": "secret",
            },
        ]

    @Get("/raw")
    async def get_raw(self):
        return {
            "message": "No serializer applied",
            "internal": True,
        }


# --------------------------------------------------
# Module
# --------------------------------------------------

@Module(
    controllers=[SerializationController],
)
class SerializationModule:
    pass


# --------------------------------------------------
# Fixture
# --------------------------------------------------

@pytest.fixture
def client():

    app = create_fastapi_app(
        container=Container(),
        modules=[SerializationModule],
    )

    with TestClient(app) as test_client:
        yield test_client


# --------------------------------------------------
# Tests
# --------------------------------------------------

def test_serialization_excludes_undefined_fields(client):

    response = client.get("/serialization/profile")

    assert response.status_code == 200
    assert response.json() == {
        "id": 1,
        "name": "Raju",
        "email": "raju@example.com",
    }

    assert "password_hash" not in response.json()
    assert "internal_id" not in response.json()


def test_serialization_supports_aliases(client):

    response = client.get("/serialization/alias")

    assert response.status_code == 200
    assert response.json() == {
        "id": 1,
        "userName": "Raju",
    }


def test_serialization_supports_nested_models(client):

    response = client.get("/serialization/nested")

    assert response.status_code == 200
    assert response.json() == {
        "id": 1,
        "name": "Raju",
        "address": {
            "city": "Janakpur",
            "country": "Nepal",
        },
    }


def test_serialization_supports_lists(client):

    response = client.get("/serialization/users")

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": 1,
            "name": "Raju",
            "email": "raju@example.com",
        },
        {
            "id": 2,
            "name": "Alex",
            "email": "alex@example.com",
        },
    ]


def test_routes_without_serializer_remain_unchanged(client):

    response = client.get("/serialization/raw")

    assert response.status_code == 200
    assert response.json() == {
        "message": "No serializer applied",
        "internal": True,
    }
