
import pytest
from fastapi import Response
from fastapi.testclient import TestClient

from pynest import (
    Container,
    Controller,
    Get,
    Module,
    Cookie,
    SetCookie,
    ClearCookie,
    create_fastapi_app,
)


# --------------------------------------------------
# Read cookies
# --------------------------------------------------

@Controller("/cookies")
class ReadCookieController:

    @Get("/read")
    async def read_cookie(
        self,
        session: str = Cookie("session"),
    ):
        return {"session": session}

    @Get("/optional")
    async def optional_cookie(
        self,
        session: str = Cookie("session", default="guest"),
    ):
        return {"session": session}

    @Get("/missing")
    async def missing_cookie(
        self,
        session: str = Cookie("session"),
    ):
        return {"session": session}


# --------------------------------------------------
# Set cookies
# --------------------------------------------------

@Controller("/cookies")
class SetCookieController:

    @SetCookie(
        "access_token",
        "test-token",
        httponly=True,
        secure=True,
        samesite="strict",
        max_age=3600,
    )
    @Get("/set")
    async def set_cookie(self):
        return {"message": "cookie set"}

    @SetCookie("first", "one")
    @SetCookie("second", "two")
    @Get("/multiple")
    async def set_multiple_cookies(self):
        return {"message": "multiple cookies"}

    @SetCookie(
        "session",
        "session-value",
        path="/",
        domain="example.com",
        httponly=True,
        secure=True,
        samesite="lax",
    )
    @Get("/options")
    async def cookie_options(self):
        return {"message": "options"}


# --------------------------------------------------
# Clear cookies
# --------------------------------------------------

@Controller("/cookies")
class ClearCookieController:

    @ClearCookie("access_token")
    @Get("/clear")
    async def clear_cookie(self):
        return {"message": "cookie cleared"}

    @ClearCookie("session", path="/", httponly=True)
    @Get("/clear-options")
    async def clear_cookie_options(self):
        return {"message": "cookie cleared"}


# --------------------------------------------------
# Direct Response
# --------------------------------------------------

@Controller("/cookies")
class DirectCookieController:

    @SetCookie(
        "direct_cookie",
        "direct-value",
        httponly=True,
    )
    @Get("/direct")
    async def direct_response(self):
        return Response(
            content="direct response",
            media_type="text/plain",
        )


# --------------------------------------------------
# Module
# --------------------------------------------------

@Module(
    controllers=[
        ReadCookieController,
        SetCookieController,
        ClearCookieController,
        DirectCookieController,
    ],
)
class CookieModule:
    pass


# --------------------------------------------------
# Test client
# --------------------------------------------------

@pytest.fixture
def client():
    app = create_fastapi_app(
        container=Container(),
        modules=[CookieModule],
    )

    return TestClient(app)


# --------------------------------------------------
# Read cookie tests
# --------------------------------------------------

def test_read_existing_cookie(client):
    response = client.get(
        "/cookies/read",
        cookies={"session": "abc123"},
    )

    assert response.status_code == 200
    assert response.json() == {"session": "abc123"}


def test_read_missing_cookie_returns_none(client):
    response = client.get("/cookies/missing")

    assert response.status_code == 200
    assert response.json() == {"session": None}


def test_read_cookie_default_value(client):
    response = client.get("/cookies/optional")

    assert response.status_code == 200
    assert response.json() == {"session": "guest"}


def test_read_cookie_overrides_default(client):
    response = client.get(
        "/cookies/optional",
        cookies={"session": "actual-value"},
    )

    assert response.status_code == 200
    assert response.json() == {"session": "actual-value"}


# --------------------------------------------------
# Set cookie tests
# --------------------------------------------------

def test_set_cookie(client):
    response = client.get("/cookies/set")

    assert response.status_code == 200
    assert response.json() == {"message": "cookie set"}
    assert response.cookies["access_token"] == "test-token"


def test_set_cookie_security_attributes(client):
    response = client.get("/cookies/set")

    set_cookie_header = response.headers.get("set-cookie", "").lower()

    assert "httponly" in set_cookie_header
    assert "secure" in set_cookie_header
    assert "samesite=strict" in set_cookie_header
    assert "max-age=3600" in set_cookie_header


def test_set_multiple_cookies(client):
    response = client.get("/cookies/multiple")

    assert response.status_code == 200
    assert response.cookies["first"] == "one"
    assert response.cookies["second"] == "two"

    set_cookie_headers = response.headers.get_list("set-cookie")

    assert len(set_cookie_headers) == 2


def test_set_cookie_with_options(client):
    response = client.get("/cookies/options")

    assert response.status_code == 200

    set_cookie_header = response.headers.get("set-cookie", "").lower()

    assert "session=session-value" in set_cookie_header
    assert "httponly" in set_cookie_header
    assert "secure" in set_cookie_header
    assert "samesite=lax" in set_cookie_header
    assert "domain=example.com" in set_cookie_header
    assert "path=/" in set_cookie_header


# --------------------------------------------------
# Clear cookie tests
# --------------------------------------------------

def test_clear_cookie(client):
    response = client.get("/cookies/clear")

    assert response.status_code == 200

    set_cookie_header = response.headers.get("set-cookie", "").lower()

    assert "access_token=" in set_cookie_header
    assert "max-age=0" in set_cookie_header


def test_clear_cookie_with_options(client):
    response = client.get("/cookies/clear-options")

    assert response.status_code == 200

    set_cookie_header = response.headers.get("set-cookie", "").lower()

    assert "session=" in set_cookie_header
    assert "httponly" in set_cookie_header
    assert "path=/" in set_cookie_header


# --------------------------------------------------
# Direct Response tests
# --------------------------------------------------

def test_cookie_with_direct_response(client):
    response = client.get("/cookies/direct")

    assert response.status_code == 200
    assert response.text == "direct response"
    assert response.cookies["direct_cookie"] == "direct-value"

    set_cookie_header = response.headers.get("set-cookie", "").lower()

    assert "httponly" in set_cookie_header


# --------------------------------------------------
# Decorator validation tests
# --------------------------------------------------

def test_cookie_requires_name():
    with pytest.raises(ValueError):
        Cookie("")


def test_set_cookie_requires_name():
    with pytest.raises(ValueError):
        SetCookie("", "value")


def test_set_cookie_requires_string_value():
    with pytest.raises(TypeError):
        SetCookie("session", 123)


def test_set_cookie_rejects_invalid_samesite():
    with pytest.raises(ValueError):
        SetCookie(
            "session",
            "value",
            samesite="invalid",
        )


def test_set_cookie_rejects_invalid_max_age():
    with pytest.raises(TypeError):
        SetCookie(
            "session",
            "value",
            max_age="3600",
        )


def test_clear_cookie_requires_name():
    with pytest.raises(ValueError):
        ClearCookie("")
