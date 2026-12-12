
from dataclasses import dataclass


@dataclass(frozen=True)
class MiddlewareConfiguration:
    middlewares: tuple[type, ...]
    routes: tuple


class MiddlewareConfigProxy:

    def __init__(self, consumer, middlewares):
        self.consumer = consumer
        self.middlewares = tuple(middlewares)

    def for_routes(self, *routes):
        self.consumer.add_configuration(
            MiddlewareConfiguration(
                middlewares=self.middlewares,
                routes=tuple(routes),
            )
        )

        return self.consumer


class MiddlewareConfigurationConsumer:

    def __init__(self):
        self.configurations = []

    def apply(self, *middlewares: type):
        if not middlewares:
            raise ValueError(
                "At least one middleware must be provided."
            )

        return MiddlewareConfigProxy(
            self,
            middlewares,
        )

    def add_configuration(
        self,
        configuration: MiddlewareConfiguration,
    ):
        self.configurations.append(configuration)

    def get_configurations(self):
        return tuple(self.configurations)
