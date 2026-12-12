
import pytest

from pydantic import BaseModel
from fastapi.testclient import TestClient

from pynest import (
    Body,
    Controller,
    CurrentUser,
    Get,
    Headers,
    Injectable,
    Ip,
    Module,
    Param,
    Pipe,
    Post,
    Query,
    Request,
    UsePipes,
    Middleware,
    create_fastapi_app,
    Container,
)


# --------------------------------------------------
# Request models
# --------------------------------------------------

class CreateUserDto(BaseModel):
    name: str
    age: int


# --------------------------------------------------
# Middleware
# --------------------------------------------------

class AuthenticationMiddleware(Middleware):

    async def use(self, request, call_next):
        request.state.user = {
            "id": 10,
            "username": "test-user",
        }

        return await call_next(request)


# --------------------------------------------------
# Pipes
# --------------------------------------------------

class UppercasePipe(Pipe):

    async def transform(self, value, metadata):
        if isinstance(value, str):
            return value.upper()

        return value


# --------------------------------------------------
# Controllers
# --------------------------------------------------

@Controller("/parameters")
class ParameterController:

    @Get("/{user_id}")
    def get_user(
        self,
        user_id: int = Param("user_id"),
        page: int = Query("page"),
    ):
        return {
            "user_id": user_id,
            "page": page,
        }

    @Get("/headers")
    def get_headers(
        self,
        authorization: str = Headers("authorization"),
    ):
        return {
            "authorization": authorization,
        }

    @Post("/body")
    def create_user(
        self,
        user: CreateUserDto = Body(),
    ):
        return {
            "name": user.name,
            "age": user.age,
        }

    @Get("/request")
    def get_request(
        self,
        request = Request(),
    ):
        return {
            "method": request.method,
            "path": request.url.path,
        }

    @Get("/current-user")
    def get_current_user(
        self,
        user = CurrentUser(),
    ):
        return user

    @Get("/ip")
    def get_ip(
        self,
        ip = Ip(),
    ):
        return {
            "ip": ip,
        }


@Controller("/pipes")
@UsePipes(UppercasePipe)
class PipeController:

    @Get("/{name}")
    def get_name(
        self,
        name: str = Param("name"),
    ):
        return {
            "name": name,
        }


# --------------------------------------------------
# Modules
# --------------------------------------------------

@Module(
    controllers=[
        ParameterController,
    ],
)
class ParameterModule:
    pass


@Module(
    controllers=[
        PipeController,
    ],
)
class PipeModule:
    pass


# --------------------------------------------------
# Fixtures
# --------------------------------------------------

@pytest.fixture
def parameter_client():

    app = create_fastapi_app(
        container=Container(),
        modules=[ParameterModule],
        middlewares=[AuthenticationMiddleware],
    )

    with TestClient(app) as client:
        yield client


@pytest.fixture
def pipe_client():

    app = create_fastapi_app(
        container=Container(),
        modules=[PipeModule],
    )

    with TestClient(app) as client:
        yield client


# --------------------------------------------------
# Path and query parameters
# --------------------------------------------------

def test_path_and_query_parameters(parameter_client):

    response = parameter_client.get(
        "/parameters/25?page=3"
    )

    assert response.status_code == 200

    assert response.json() == {
        "user_id": 25,
        "page": 3,
    }


def test_invalid_path_parameter_returns_validation_error(
    parameter_client,
):

    response = parameter_client.get(
        "/parameters/invalid?page=3"
    )

    assert response.status_code == 422


def test_missing_required_query_parameter_returns_validation_error(
    parameter_client,
):

    response = parameter_client.get(
        "/parameters/25"
    )

    assert response.status_code == 422


# --------------------------------------------------
# Headers
# --------------------------------------------------

def test_header_parameter(parameter_client):

    response = parameter_client.get(
        "/parameters/headers",
        headers={
            "authorization": "Bearer test-token",
        },
    )

    assert response.status_code == 200

    assert response.json() == {
        "authorization": "Bearer test-token",
    }


def test_missing_required_header_returns_validation_error(
    parameter_client,
):

    response = parameter_client.get(
        "/parameters/headers"
    )

    assert response.status_code == 422


# --------------------------------------------------
# Request body
# --------------------------------------------------

def test_body_parameter(parameter_client):

    response = parameter_client.post(
        "/parameters/body",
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


def test_invalid_body_returns_validation_error(parameter_client):

    response = parameter_client.post(
        "/parameters/body",
        json={
            "name": "Raju",
            "age": "invalid",
        },
    )

    assert response.status_code == 422


def test_missing_body_returns_validation_error(parameter_client):

    response = parameter_client.post(
        "/parameters/body"
    )

    assert response.status_code == 422


# --------------------------------------------------
# Request injection
# --------------------------------------------------

def test_request_parameter(parameter_client):

    response = parameter_client.get(
        "/parameters/request"
    )

    assert response.status_code == 200

    assert response.json() == {
        "method": "GET",
        "path": "/parameters/request",
    }


# --------------------------------------------------
# Current user
# --------------------------------------------------

def test_current_user_parameter(parameter_client):

    response = parameter_client.get(
        "/parameters/current-user"
    )

    assert response.status_code == 200

    assert response.json() == {
        "id": 10,
        "username": "test-user",
    }


# --------------------------------------------------
# Client IP
# --------------------------------------------------

def test_ip_parameter(parameter_client):

    response = parameter_client.get(
        "/parameters/ip"
    )

    assert response.status_code == 200

    assert response.json() == {
        "ip": "testclient",
    }


# --------------------------------------------------
# Pipes
# --------------------------------------------------

def test_custom_parameter_works_with_pipes(pipe_client):

    response = pipe_client.get(
        "/pipes/raju"
    )

    assert response.status_code == 200

    assert response.json() == {
        "name": "RAJU",
    }
