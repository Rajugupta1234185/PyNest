
import inspect
from typing import Any


class ResolutionContext:

    def __init__(self):
        self._instances: dict[object, Any] = {}
        self._created_instances: list[Any] = []
        self._initialized_instances: set[int] = set()
        self._closed = False

    def get(self, token: object) -> Any | None:
        return self._instances.get(token)

    def contains(self, token: object) -> bool:
        return token in self._instances

    def set(self, token: object, instance: Any):
        if self._closed:
            raise RuntimeError(
                "Cannot add instances to a closed ResolutionContext."
            )

        self._instances[token] = instance
        self._created_instances.append(instance)

    @property
    def created_instances(self) -> tuple:
        return tuple(self._created_instances)

    async def initialize_instance(self, instance: Any):
        instance_id = id(instance)

        if instance_id in self._initialized_instances:
            return

        hook = getattr(instance, "on_init", None)

        if callable(hook):
            result = hook()

            if inspect.isawaitable(result):
                await result

        self._initialized_instances.add(instance_id)

    async def close(self):

        if self._closed:
            return

        try:
            for instance in reversed(self._created_instances):

                instance_id = id(instance)

                if instance_id not in self._initialized_instances:
                    continue

                hook = getattr(instance, "on_destroy", None)

                try:
                    if callable(hook):
                        result = hook()

                        if inspect.isawaitable(result):
                            await result

                finally:
                    self._initialized_instances.discard(instance_id)

        finally:
            self.clear()
            self._closed = True

    def clear(self):
        self._instances.clear()
        self._created_instances.clear()
        self._initialized_instances.clear()
