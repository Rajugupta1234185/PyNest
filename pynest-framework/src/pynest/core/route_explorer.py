
import inspect
from dataclasses import dataclass, field

from pynest.core.exceptions import ModuleDefinitionException
from pynest.decorators.parameter_decorators import (
    ParameterDecorator,
    ParameterMetadata,
)


@dataclass
class RouteDefinition:
    controller: type
    handler_name: str
    method: str
    path: str
    parameters: dict[str, ParameterMetadata] = field(
        default_factory=dict
    )
    response_type: str = "http"


class RouteExplorer:

    SUPPORTED_PARAMETER_SOURCES = {
        "path",
        "query",
        "body",
        "headers",
        "cookie",
        "request",
        "current_user",
        "ip",
        "uploaded_file",
        "uploaded_files",
    }

    SUPPORTED_RESPONSE_TYPES = {
        "http",
        "sse",
    }

    def explore(self, controller_class: type) -> list[RouteDefinition]:

        controller_metadata = getattr(
            controller_class,
            "__pynest_controller__",
            None,
        )

        if controller_metadata is None:
            raise ModuleDefinitionException(
                f"{controller_class.__name__} is not decorated "
                "with @Controller."
            )

        prefix = controller_metadata.prefix

        methods = inspect.getmembers(
            controller_class,
            predicate=inspect.isfunction,
        )

        routes = []

        for handler_name, handler in methods:

            route_metadata = getattr(
                handler,
                "__pynest_route__",
                None,
            )

            if route_metadata is None:
                continue

            response_type = getattr(
                route_metadata,
                "response_type",
                "http",
            )

            if response_type not in self.SUPPORTED_RESPONSE_TYPES:
                raise ModuleDefinitionException(
                    f"Unsupported response type '{response_type}' "
                    f"on {controller_class.__name__}.{handler_name}."
                )

            if response_type == "sse" and route_metadata.method.upper() != "GET":
                raise ModuleDefinitionException(
                    "SSE routes must use the GET HTTP method."
                )

            path = self._combine_paths(
                prefix,
                route_metadata.path,
            )

            parameter_metadata = self._discover_parameters(
                handler
            )

            routes.append(
                RouteDefinition(
                    controller=controller_class,
                    handler_name=handler_name,
                    method=route_metadata.method,
                    path=path,
                    parameters=parameter_metadata,
                    response_type=response_type,
                )
            )

        return routes

    @classmethod
    def _discover_parameters(cls, handler):

        signature = inspect.signature(handler)

        parameters = {}

        for name, parameter in signature.parameters.items():

            if name in {"self", "cls"}:
                continue

            default = parameter.default

            if not isinstance(default, ParameterDecorator):
                continue

            metadata = default.metadata

            if metadata.source not in cls.SUPPORTED_PARAMETER_SOURCES:
                raise ModuleDefinitionException(
                    f"Unsupported parameter source "
                    f"'{metadata.source}' for parameter '{name}'."
                )

            if metadata.source == "path" and not metadata.name:
                raise ModuleDefinitionException(
                    f"Path parameter '{name}' requires a name."
                )

            if metadata.source in {
                "cookie",
                "uploaded_file",
                "uploaded_files",
            } and (
                not isinstance(metadata.name, str)
                or not metadata.name.strip()
            ):
                raise ModuleDefinitionException(
                    f"Parameter '{name}' requires a valid "
                    f"name for source '{metadata.source}'."
                )

            if name in parameters:
                raise ModuleDefinitionException(
                    f"Duplicate parameter metadata for '{name}'."
                )

            parameters[name] = metadata

        return parameters

    @staticmethod
    def _combine_paths(prefix: str, path: str) -> str:

        if not prefix:
            return path or "/"

        if not path:
            return prefix

        return f"{prefix.rstrip('/')}/{path.lstrip('/')}"
