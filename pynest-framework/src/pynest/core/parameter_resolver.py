
from fastapi import Request

from pynest.core.exceptions import ModuleDefinitionException
from pynest.decorators.parameter_decorators import ParameterMetadata


class ParameterResolver:

    def resolve(
        self,
        metadata: ParameterMetadata,
        request: Request,
    ):
        source = metadata.source

        if source == "request":
            django_request = getattr(
                getattr(request, "state", None),
                "django_request",
                None,
            )
            return django_request or request

        if source == "current_user":
            user = getattr(request.state, "user", None)

            if user is None:
                user = getattr(request.state, "current_user", None)

            return user

        if source == "ip":
            if request.client is None:
                return None

            return request.client.host

        if source == "headers":
            if metadata.name is None:
                return dict(request.headers)

            return request.headers.get(metadata.name)

        if source == "cookie":
            if metadata.name is None:
                raise ModuleDefinitionException(
                    "Cookie parameter requires a cookie name."
                )

            return request.cookies.get(
                metadata.name,
                None if metadata.default is ... else metadata.default,
            )

        raise ModuleDefinitionException(
            f"Unsupported internally resolved parameter source: "
            f"'{source}'."
        )
