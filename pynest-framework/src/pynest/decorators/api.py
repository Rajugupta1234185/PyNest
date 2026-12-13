
from dataclasses import dataclass
from typing import Any


# =========================================================
# Internal metadata helpers
# =========================================================

def _append_metadata(
    target,
    attribute: str,
    value: Any,
) -> None:
    """
    Append metadata without overwriting metadata
    added by other decorators.
    """
    existing = getattr(target, attribute, ())

    setattr(
        target,
        attribute,
        (*existing, value),
    )


def _validate_scheme_name(scheme_name: str) -> None:
    if (
        not isinstance(scheme_name, str)
        or not scheme_name.strip()
    ):
        raise ValueError(
            "Security scheme name cannot be empty."
        )


# =========================================================
# API Tags
# =========================================================

def ApiTags(*tags: str):
    """
    Add OpenAPI tags to a controller or endpoint.

    Example:

        @ApiTags("Users", "Authentication")
        class UsersController:
            ...
    """
    if not tags:
        raise ValueError(
            "ApiTags requires at least one tag."
        )

    if any(
        not isinstance(tag, str) or not tag.strip()
        for tag in tags
    ):
        raise ValueError(
            "ApiTags values must be non-empty strings."
        )

    def decorator(target):
        target.__pynest_api_tags__ = tuple(tags)
        return target

    return decorator


# =========================================================
# API Operation
# =========================================================

def ApiOperation(
    *,
    summary: str | None = None,
    description: str | None = None,
    operation_id: str | None = None,
    deprecated: bool = False,
):
    """
    Add OpenAPI operation metadata.

    Example:

        @ApiOperation(
            summary="Get users",
            description="Returns all users.",
            operation_id="get_users",
        )
    """
    if (
        summary is not None
        and not isinstance(summary, str)
    ):
        raise TypeError(
            "summary must be a string."
        )

    if (
        description is not None
        and not isinstance(description, str)
    ):
        raise TypeError(
            "description must be a string."
        )

    if (
        operation_id is not None
        and (
            not isinstance(operation_id, str)
            or not operation_id.strip()
        )
    ):
        raise ValueError(
            "operation_id must be a non-empty string."
        )

    if not isinstance(deprecated, bool):
        raise TypeError(
            "deprecated must be a boolean."
        )

    metadata = {
        "summary": summary,
        "description": description,
        "operation_id": operation_id,
        "deprecated": deprecated,
    }

    def decorator(handler):
        handler.__pynest_api_operation__ = metadata
        return handler

    return decorator


# =========================================================
# API Response
# =========================================================

def ApiResponse(
    status_code: int,
    *,
    description: str = "Successful Response",
    model: type | None = None,
    content: dict | None = None,
    headers: dict | None = None,
):
    """
    Document an HTTP response.

    Example:

        @ApiResponse(
            200,
            description="User retrieved successfully",
        )

        @ApiResponse(
            404,
            description="User not found",
        )
    """
    if (
        isinstance(status_code, bool)
        or not isinstance(status_code, int)
        or not 100 <= status_code <= 599
    ):
        raise ValueError(
            "Invalid HTTP response status code."
        )

    if not isinstance(description, str):
        raise TypeError(
            "Response description must be a string."
        )

    if model is not None and not isinstance(model, type):
        raise TypeError(
            "Response model must be a class."
        )

    if model is not None and content is not None:
        raise ValueError(
            "Specify either model or content, not both."
        )

    if content is not None and not isinstance(content, dict):
        raise TypeError(
            "Response content must be a dictionary."
        )

    if headers is not None and not isinstance(headers, dict):
        raise TypeError(
            "Response headers must be a dictionary."
        )

    metadata = {
        "description": description,
    }

    if model is not None:
        metadata["model"] = model

    if content is not None:
        metadata["content"] = content

    if headers is not None:
        metadata["headers"] = headers

    def decorator(handler):
        _append_metadata(
            handler,
            "__pynest_api_responses__",
            (status_code, metadata),
        )

        return handler

    return decorator


# =========================================================
# Security
# =========================================================

def _security_decorator(
    scheme_name: str,
    scheme: dict,
):
    _validate_scheme_name(scheme_name)

    def decorator(target):

        _append_metadata(
            target,
            "__pynest_api_security__",
            {scheme_name: []},
        )

        _append_metadata(
            target,
            "__pynest_api_security_schemes__",
            (scheme_name, scheme),
        )

        return target

    return decorator


def ApiBearerAuth(
    scheme_name: str = "BearerAuth",
    *,
    bearer_format: str = "JWT",
    description: str | None = None,
):
    """
    Configure HTTP Bearer authentication.

    Example:

        @ApiBearerAuth()
        class UsersController:
            ...

        @ApiBearerAuth("JWT")
        def protected_endpoint(self):
            ...
    """
    _validate_scheme_name(scheme_name)

    if not isinstance(bearer_format, str):
        raise TypeError(
            "bearer_format must be a string."
        )

    if (
        description is not None
        and not isinstance(description, str)
    ):
        raise TypeError(
            "description must be a string."
        )

    scheme = {
        "type": "http",
        "scheme": "bearer",
        "bearerFormat": bearer_format,
    }

    if description is not None:
        scheme["description"] = description

    return _security_decorator(
        scheme_name,
        scheme,
    )


def ApiBasicAuth(
    scheme_name: str = "BasicAuth",
    *,
    description: str | None = None,
):
    """
    Configure HTTP Basic authentication.

    Example:

        @ApiBasicAuth()
        class AdminController:
            ...
    """
    _validate_scheme_name(scheme_name)

    if (
        description is not None
        and not isinstance(description, str)
    ):
        raise TypeError(
            "description must be a string."
        )

    scheme = {
        "type": "http",
        "scheme": "basic",
    }

    if description is not None:
        scheme["description"] = description

    return _security_decorator(
        scheme_name,
        scheme,
    )


# =========================================================
# API Parameters
# =========================================================

def _api_parameter(
    location: str,
    name: str,
    *,
    description: str | None = None,
    required: bool = False,
    schema: dict | None = None,
    deprecated: bool = False,
    example: Any = None,
):
    """
    Internal OpenAPI parameter decorator.
    """
    if (
        not isinstance(name, str)
        or not name.strip()
    ):
        raise ValueError(
            "API parameter name cannot be empty."
        )

    if not isinstance(required, bool):
        raise TypeError(
            "required must be a boolean."
        )

    if not isinstance(deprecated, bool):
        raise TypeError(
            "deprecated must be a boolean."
        )

    if (
        description is not None
        and not isinstance(description, str)
    ):
        raise TypeError(
            "description must be a string."
        )

    if schema is not None and not isinstance(schema, dict):
        raise TypeError(
            "schema must be a dictionary."
        )

    if location == "path":
        required = True

    parameter = {
        "name": name,
        "in": location,
        "required": required,
        "deprecated": deprecated,
    }

    if description is not None:
        parameter["description"] = description

    # Let FastAPI's generated parameter schema remain intact
    # when the user does not explicitly provide a schema.
    if schema is not None:
        parameter["schema"] = dict(schema)

    if example is not None:
        parameter["example"] = example

    def decorator(handler):
        _append_metadata(
            handler,
            "__pynest_api_parameters__",
            parameter,
        )

        return handler

    return decorator


def ApiQuery(
    name: str,
    *,
    description: str | None = None,
    required: bool = False,
    schema: dict | None = None,
    deprecated: bool = False,
    example: Any = None,
):
    """
    Document a query parameter.

    Example:

        @ApiQuery(
            "search",
            description="Search users",
            required=False,
        )
    """
    return _api_parameter(
        "query",
        name,
        description=description,
        required=required,
        schema=schema,
        deprecated=deprecated,
        example=example,
    )


def ApiParam(
    name: str,
    *,
    description: str | None = None,
    schema: dict | None = None,
    deprecated: bool = False,
    example: Any = None,
):
    """
    Document a path parameter.

    Path parameters are always required.

    Example:

        @ApiParam(
            "user_id",
            description="User identifier",
            schema={"type": "integer"},
        )
    """
    return _api_parameter(
        "path",
        name,
        description=description,
        required=True,
        schema=schema,
        deprecated=deprecated,
        example=example,
    )


def ApiHeader(
    name: str,
    *,
    description: str | None = None,
    required: bool = False,
    schema: dict | None = None,
    deprecated: bool = False,
    example: Any = None,
):
    """
    Document an HTTP header parameter.

    Example:

        @ApiHeader(
            "X-Request-ID",
            description="Request tracking ID",
        )
    """
    return _api_parameter(
        "header",
        name,
        description=description,
        required=required,
        schema=schema,
        deprecated=deprecated,
        example=example,
    )


# =========================================================
# API Request Body
# =========================================================

def ApiBody(
    *,
    description: str | None = None,
    required: bool = True,
    content_type: str = "application/json",
    schema: dict | None = None,
    example: Any = None,
):
    """
    Document an endpoint request body.

    Example:

        @ApiBody(
            description="User information",
            schema={
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                },
            },
        )
    """
    if not isinstance(required, bool):
        raise TypeError(
            "required must be a boolean."
        )

    if (
        not isinstance(content_type, str)
        or not content_type.strip()
    ):
        raise ValueError(
            "content_type cannot be empty."
        )

    if schema is not None and not isinstance(schema, dict):
        raise TypeError(
            "schema must be a dictionary."
        )

    if (
        description is not None
        and not isinstance(description, str)
    ):
        raise TypeError(
            "description must be a string."
        )

    media_type = {
        "schema": dict(schema) if schema is not None else {},
    }

    if example is not None:
        media_type["example"] = example

    request_body = {
        "required": required,
        "content": {
            content_type: media_type,
        },
    }

    if description is not None:
        request_body["description"] = description

    def decorator(handler):
        handler.__pynest_api_body__ = request_body
        return handler

    return decorator


# =========================================================
# API Documentation Metadata
# =========================================================

@dataclass(frozen=True)
class ApiDocumentation:
    """
    Normalized OpenAPI metadata for a controller endpoint.
    """

    tags: tuple = ()

    operation: dict | None = None

    responses: dict | None = None

    parameters: tuple = ()

    request_body: dict | None = None

    security: tuple = ()

    security_schemes: tuple = ()


# =========================================================
# Documentation Metadata Resolver
# =========================================================

def get_api_documentation(
    controller: type,
    handler,
) -> ApiDocumentation:
    """
    Collect controller-level and handler-level
    OpenAPI metadata.

    Controller-level tags and security settings are
    inherited by its endpoints.
    """

    # -----------------------------------------
    # Tags
    # -----------------------------------------

    controller_tags = getattr(
        controller,
        "__pynest_api_tags__",
        (),
    )

    handler_tags = getattr(
        handler,
        "__pynest_api_tags__",
        (),
    )

    tags = tuple(
        dict.fromkeys(
            (*controller_tags, *handler_tags)
        )
    )

    # -----------------------------------------
    # Operation
    # -----------------------------------------

    operation = getattr(
        handler,
        "__pynest_api_operation__",
        None,
    )

    if operation is not None:
        operation = dict(operation)

    # -----------------------------------------
    # Responses
    # -----------------------------------------

    response_items = getattr(
        handler,
        "__pynest_api_responses__",
        (),
    )

    responses = {}

    for status_code, response_metadata in response_items:
        responses[str(status_code)] = dict(
            response_metadata
        )

    # -----------------------------------------
    # Parameters
    # -----------------------------------------

    parameters = getattr(
        handler,
        "__pynest_api_parameters__",
        (),
    )

    parameters = tuple(
        dict(parameter)
        for parameter in parameters
    )

    # -----------------------------------------
    # Request Body
    # -----------------------------------------

    request_body = getattr(
        handler,
        "__pynest_api_body__",
        None,
    )

    if request_body is not None:
        request_body = dict(request_body)

    # -----------------------------------------
    # Security
    # -----------------------------------------

    controller_security = getattr(
        controller,
        "__pynest_api_security__",
        (),
    )

    handler_security = getattr(
        handler,
        "__pynest_api_security__",
        (),
    )

    security = (
        *controller_security,
        *handler_security,
    )

    # -----------------------------------------
    # Security Schemes
    # -----------------------------------------

    controller_schemes = getattr(
        controller,
        "__pynest_api_security_schemes__",
        (),
    )

    handler_schemes = getattr(
        handler,
        "__pynest_api_security_schemes__",
        (),
    )

    security_schemes = (
        *controller_schemes,
        *handler_schemes,
    )

    return ApiDocumentation(
        tags=tags,
        operation=operation,
        responses=responses or None,
        parameters=parameters,
        request_body=request_body,
        security=security,
        security_schemes=security_schemes,
    )


# =========================================================
# Public Exports
# =========================================================

__all__ = [
    "ApiTags",
    "ApiOperation",
    "ApiResponse",
    "ApiBearerAuth",
    "ApiBasicAuth",
    "ApiQuery",
    "ApiParam",
    "ApiHeader",
    "ApiBody",
    "ApiDocumentation",
    "get_api_documentation",
]
