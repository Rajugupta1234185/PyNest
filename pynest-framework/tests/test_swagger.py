
import pytest

from pynest import (
    Container,
    Module,
    Controller,
    Get,
    Post,
    ApiTags,
    ApiOperation,
    ApiResponse,
    ApiBearerAuth,
    ApiBasicAuth,
    ApiQuery,
    ApiParam,
    ApiHeader,
    ApiBody,
)

from pynest.integrations.fastapi import create_fastapi_app


# -----------------------------------------
# Decorator validation
# -----------------------------------------


def test_api_tags():
    @ApiTags("Users", "Authentication")
    class Example:
        pass

    assert Example.__pynest_api_tags__ == (
        "Users",
        "Authentication",
    )


def test_api_tags_rejects_empty():
    with pytest.raises(ValueError):
        ApiTags()


def test_api_tags_rejects_invalid_values():
    with pytest.raises(ValueError):
        ApiTags("Users", "")


def test_api_operation():
    def handler():
        pass

    ApiOperation(
        summary="Get users",
        description="Returns all users",
        operation_id="get_users",
        deprecated=True,
    )(handler)

    metadata = handler.__pynest_api_operation__

    assert metadata["summary"] == "Get users"
    assert metadata["description"] == "Returns all users"
    assert metadata["operation_id"] == "get_users"
    assert metadata["deprecated"] is True


def test_api_operation_validation():
    with pytest.raises(TypeError):
        ApiOperation(summary=123)


def test_api_response():
    def handler():
        pass

    ApiResponse(
        201,
        description="Created",
    )(handler)

    responses = handler.__pynest_api_responses__

    assert responses[0][0] == 201
    assert responses[0][1]["description"] == "Created"


@pytest.mark.parametrize(
    "status_code",
    [99, 600, True, "200"],
)
def test_invalid_api_response_status(status_code):
    with pytest.raises(ValueError):
        ApiResponse(status_code)


def test_api_response_rejects_model_and_content():
    with pytest.raises(ValueError):
        ApiResponse(
            200,
            model=dict,
            content={},
        )


def test_bearer_auth():
    class Example:
        pass

    ApiBearerAuth()(Example)

    assert Example.__pynest_api_security__ == (
        {"BearerAuth": []},
    )

    schemes = Example.__pynest_api_security_schemes__

    assert schemes[0][0] == "BearerAuth"
    assert schemes[0][1]["scheme"] == "bearer"


def test_basic_auth():
    class Example:
        pass

    ApiBasicAuth()(Example)

    scheme = Example.__pynest_api_security_schemes__[0][1]

    assert scheme["type"] == "http"
    assert scheme["scheme"] == "basic"


def test_api_query():
    def handler():
        pass

    ApiQuery(
        "search",
        description="Search users",
    )(handler)

    parameter = handler.__pynest_api_parameters__[0]

    assert parameter["name"] == "search"
    assert parameter["in"] == "query"
    assert parameter["description"] == "Search users"


def test_api_param():
    def handler():
        pass

    ApiParam("user_id")(handler)

    parameter = handler.__pynest_api_parameters__[0]

    assert parameter["name"] == "user_id"
    assert parameter["in"] == "path"
    assert parameter["required"] is True


def test_api_header():
    def handler():
        pass

    ApiHeader("X-Request-ID")(handler)

    parameter = handler.__pynest_api_parameters__[0]

    assert parameter["name"] == "X-Request-ID"
    assert parameter["in"] == "header"


def test_api_body():
    def handler():
        pass

    ApiBody(
        description="User data",
        schema={
            "type": "object",
            "properties": {
                "name": {"type": "string"},
            },
        },
    )(handler)

    body = handler.__pynest_api_body__

    assert body["required"] is True
    assert "application/json" in body["content"]
    assert body["description"] == "User data"


# -----------------------------------------
# Integration fixtures
# -----------------------------------------


@Controller("/users")
@ApiTags("Users")
@ApiBearerAuth()
class UsersController:

    @Get("/{user_id}")
    @ApiOperation(
        summary="Get user",
        description="Retrieve a user by ID",
        operation_id="get_user",
    )
    @ApiParam(
        "user_id",
        description="User identifier",
        schema={"type": "integer"},
    )
    @ApiQuery(
        "include_profile",
        description="Include user profile",
    )
    @ApiHeader("X-Request-ID")
    @ApiResponse(
        200,
        description="User retrieved",
    )
    @ApiResponse(
        404,
        description="User not found",
    )
    def find_one(self, user_id: int):
        return {"id": user_id}

    @Post("/")
    @ApiOperation(summary="Create user")
    @ApiBody(
        description="New user information",
        schema={
            "type": "object",
            "required": ["name"],
            "properties": {
                "name": {"type": "string"},
            },
        },
        example={"name": "Alex"},
    )
    @ApiResponse(
        201,
        description="User created",
    )
    def create(self):
        return {"created": True}


@Module(
    controllers=[UsersController],
)
class AppModule:
    pass


@pytest.fixture
def app():
    return create_fastapi_app(
        Container(),
        modules=[AppModule],
        title="PyNest API",
        version="1.0.0",
    )


@pytest.fixture
def openapi(app):
    return app.openapi()


# -----------------------------------------
# OpenAPI integration
# -----------------------------------------


def test_openapi_information(openapi):
    assert openapi["info"]["title"] == "PyNest API"
    assert openapi["info"]["version"] == "1.0.0"


def test_swagger_and_redoc_enabled(app):
    paths = {
        route.path
        for route in app.routes
    }

    assert "/docs" in paths
    assert "/redoc" in paths
    assert "/openapi.json" in paths


def test_controller_tags(openapi):
    operation = openapi["paths"]["/users/{user_id}"]["get"]

    assert "Users" in operation["tags"]


def test_operation_metadata(openapi):
    operation = openapi["paths"]["/users/{user_id}"]["get"]

    assert operation["summary"] == "Get user"
    assert operation["description"] == "Retrieve a user by ID"
    assert operation["operationId"] == "get_user"


def test_response_documentation(openapi):
    operation = openapi["paths"]["/users/{user_id}"]["get"]

    assert "200" in operation["responses"]
    assert "404" in operation["responses"]

    assert (
        operation["responses"]["404"]["description"]
        == "User not found"
    )


def test_path_parameter_documentation(openapi):
    operation = openapi["paths"]["/users/{user_id}"]["get"]

    parameters = operation["parameters"]

    user_id = next(
        parameter
        for parameter in parameters
        if parameter["name"] == "user_id"
    )

    assert user_id["in"] == "path"
    assert user_id["required"] is True
    assert user_id["schema"]["type"] == "integer"


def test_query_parameter_documentation(openapi):
    operation = openapi["paths"]["/users/{user_id}"]["get"]

    parameter = next(
        parameter
        for parameter in operation["parameters"]
        if parameter["name"] == "include_profile"
    )

    assert parameter["in"] == "query"
    assert parameter["description"] == "Include user profile"


def test_header_documentation(openapi):
    operation = openapi["paths"]["/users/{user_id}"]["get"]

    parameter = next(
        parameter
        for parameter in operation["parameters"]
        if parameter["name"] == "X-Request-ID"
    )

    assert parameter["in"] == "header"


def test_bearer_security_scheme(openapi):
    schemes = openapi["components"]["securitySchemes"]

    assert schemes["BearerAuth"]["type"] == "http"
    assert schemes["BearerAuth"]["scheme"] == "bearer"


def test_bearer_operation_security(openapi):
    operation = openapi["paths"]["/users/{user_id}"]["get"]

    assert {"BearerAuth": []} in operation["security"]


def test_request_body_documentation(openapi):
    operation = openapi["paths"]["/users/"]["post"]

    body = operation["requestBody"]

    assert body["required"] is True

    schema = body["content"]["application/json"]["schema"]

    assert schema["type"] == "object"
    assert "name" in schema["properties"]


def test_response_decorator_order_does_not_lose_metadata(openapi):
    operation = openapi["paths"]["/users/{user_id}"]["get"]

    assert "200" in operation["responses"]
    assert "404" in operation["responses"]


def test_api_documentation_is_optional():
    @Controller("/health")
    class HealthController:

        @Get("/")
        def check(self):
            return {"status": "ok"}

    @Module(controllers=[HealthController])
    class HealthModule:
        pass

    app = create_fastapi_app(
        Container(),
        modules=[HealthModule],
    )

    operation = app.openapi()["paths"]["/health/"]["get"]

    assert operation["responses"]
    assert "tags" not in operation or operation["tags"] == []
