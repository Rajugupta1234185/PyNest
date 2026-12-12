
from pynest.core.exceptions import RouteConflictException


class RouteValidator:

    def validate(self, routes):

        registered_routes = {}

        for route in routes:

            # Normalize the HTTP method
            method = route.method.upper()

            # Use method + path as the unique route key
            route_key = (method, route.path)

            if route_key in registered_routes:

                existing_route = registered_routes[route_key]

                raise RouteConflictException(
                    f"Route conflict detected: "
                    f"{method} {route.path} is registered by "
                    f"'{existing_route.controller.__name__}' "
                    f"and '{route.controller.__name__}'."
                )

            registered_routes[route_key] = route

        return True
