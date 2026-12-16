
from dataclasses import dataclass


@dataclass
class RouteMetadata:
    method: str
    path: str
    response_type: str = "http"


def create_route_decorator(
    method: str,
    *,
    response_type: str = "http",
):
    def decorator(path: str = ""):
        def wrapper(handler):
            handler.__pynest_route__ = RouteMetadata(
                method=method,
                path=path,
                response_type=response_type,
            )
            return handler

        return wrapper

    return decorator


Get = create_route_decorator("GET")
Post = create_route_decorator("POST")
Put = create_route_decorator("PUT")
Delete = create_route_decorator("DELETE")
Patch = create_route_decorator("PATCH")

Sse = create_route_decorator(
    "GET",
    response_type="sse",
)
