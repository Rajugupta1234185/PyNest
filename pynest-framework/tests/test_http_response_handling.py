
import pytest
from fastapi import Response
from fastapi.testclient import TestClient

from pynest import (
    Container,
    Controller,
    Get,
    HttpCode,
    Header,
    Redirect,
    Module,
    create_fastapi_app,
)


# --------------------------------------------------
# HTTP status code
# --------------------------------------------------

@Controller("/status")
class StatusController:

    @HttpCode(201)
    @Get("/created")
    async def created(self):
        return {"message": "created"}

    @HttpCode(202)
    @Get("/accepted")
    async def accepted(self):
        return {"message": "accepted"}


# --------------------------------------------------
# Response headers
# --------------------------------------------------

@Controller("/headers")
class HeaderController:

    @Header("X-App-Name", "PyNest")
    @Get("/single")
    async def single_header(self):
        return {"message": "single header"}

    @Header("X-App-Name", "PyNest")
    @Header("X-Framework-Version", "1.0")
    @Get("/multiple")
    async def multiple_headers(self):
        return {"message": "multiple headers"}


# --------------------------------------------------
# Redirects
# --------------------------------------------------

@Controller("/redirect")
class RedirectController:

    @Redirect("/redirect/target")
    @Get("/source")
    async def source(self):
        return {"message": "should not be returned"}

    @Get("/target")
    async def target(self):
        return {"message": "redirected"}

    @Redirect("/redirect/target", status_code=307)
    @Get("/temporary")
    async def temporary(self):
        return {"message": "temporary redirect"}


# --------------------------------------------------
# Direct FastAPI Response
# --------------------------------------------------

@Controller("/direct")
class DirectResponseController:

    @Get("/custom")
    async def custom_response(self):
        return Response(
            content='{"message": "custom response"}',
            status_code=202,
            media_type="application/json",
            headers={
                "X-Custom-Header": "custom-value",
            },
        )

    @Get("/plain")
    async def plain_response(self):
        return Response(
            content="Hello from PyNest",
            status_code=200,
            media_type="text/plain",
        )


# --------------------------------------------------
# Module
# --------------------------------------------------

@Module(
    controllers=[
        StatusController,
        HeaderController,
        RedirectController,
        DirectResponseController,
    ],
)
class HttpResponseModule:
    pass


# --------------------------------------------------
# Test client
# --------------------------------------------------

@pytest.fixture
def client():
    app = create_fastapi_app(
        container=Container(),
        modules=[HttpResponseModule],
    )

    return TestClient(app)


# --------------------------------------------------
# Status code tests
# --------------------------------------------------

def test_http_code_201(client):
    response = client.get("/status/created")

    assert response.status_code == 201
    assert response.json() == {"message": "created"}


def test_http_code_202(client):
    response = client.get("/status/accepted")

    assert response.status_code == 202
    assert response.json() == {"message": "accepted"}


# --------------------------------------------------
# Header tests
# --------------------------------------------------

def test_single_response_header(client):
    response = client.get("/headers/single")

    assert response.status_code == 200
    assert response.headers["X-App-Name"] == "PyNest"


def test_multiple_response_headers(client):
    response = client.get("/headers/multiple")

    assert response.status_code == 200
    assert response.headers["X-App-Name"] == "PyNest"
    assert response.headers["X-Framework-Version"] == "1.0"


# --------------------------------------------------
# Redirect tests
# --------------------------------------------------

def test_redirect_default_status_code(client):
    response = client.get(
        "/redirect/source",
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert response.headers["location"] == "/redirect/target"


def test_redirect_target(client):
    response = client.get("/redirect/source")

    assert response.status_code == 200
    assert response.json() == {"message": "redirected"}


def test_redirect_custom_status_code(client):
    response = client.get(
        "/redirect/temporary",
        follow_redirects=False,
    )

    assert response.status_code == 307
    assert response.headers["location"] == "/redirect/target"


# --------------------------------------------------
# Direct Response tests
# --------------------------------------------------

def test_direct_custom_response(client):
    response = client.get("/direct/custom")

    assert response.status_code == 202
    assert response.json() == {
        "message": "custom response",
    }
    assert response.headers["X-Custom-Header"] == "custom-value"


def test_direct_plain_text_response(client):
    response = client.get("/direct/plain")

    assert response.status_code == 200
    assert response.text == "Hello from PyNest"
    assert response.headers["content-type"].startswith("text/plain")
