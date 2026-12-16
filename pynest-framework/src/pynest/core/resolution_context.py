
import inspect
from typing import Any


class ResolutionContext:

    def __init__(self):
        self._instances: dict[object, Any] = {}
        self._created_instances: list[Any] = []
        self._initialized_instances: set[int] = set()
        self._closed = False

    def get(self, token):
        return self._instances.get(token)

    def contains(self, token):
        return token in self._instances

    def _ensure_open(self):
        if self._closed:
            raise RuntimeError(
                "Cannot resolve dependencies using a closed ResolutionContext."
            )

    def _track_created_instance(self, instance):
        instance_id = id(instance)

        if not any(
            id(existing) == instance_id
            for existing in self._created_instances
        ):
            self._created_instances.append(instance)

    def set(self, token, instance):
        self._ensure_open()

        self._instances[token] = instance
        self._track_created_instance(instance)

    def track_instance(self, instance):
        """
        Track an instance for this context's lifecycle without caching
        it against a dependency token.

        Used primarily for transient dependencies.
        """
        self._ensure_open()
        self._track_created_instance(instance)

    @property
    def created_instances(self):
        return tuple(self._created_instances)

    async def initialize_instance(self, instance):
        self._ensure_open()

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
