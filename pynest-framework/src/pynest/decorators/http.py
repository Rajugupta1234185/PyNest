from dataclasses import dataclass


@dataclass
class RouteMetadata:
    method: str
    path: str


def create_route_decorator(method: str):
    def decorator(path: str = ""):
        def wrapper(handler):
            handler.__pynest_route__ = RouteMetadata(
                method=method,
                path=path,
            )
            return handler

        return wrapper

    return decorator


Get = create_route_decorator("GET")
Post = create_route_decorator("POST")
Put = create_route_decorator("PUT")
Delete = create_route_decorator("DELETE")
Patch = create_route_decorator("PATCH")