
import inspect
from dataclasses import dataclass
from typing import Any, Callable, get_type_hints

from pynest.core.exceptions import (
    ProviderNotFoundException,
    CircularDependencyException,
    DependencyResolutionException,
)

from pynest.core.resolution_context import ResolutionContext


@dataclass
class ProviderDefinition:
    token: object
    implementation: type | None = None
    factory: Callable | None = None
    inject: tuple = ()
    scope: str = "singleton"


class Container:

    ALLOWED_SCOPES = {"singleton", "transient", "request"}

    def __init__(self):
        self._providers: dict[object, ProviderDefinition] = {}
        self._singletons: dict[object, Any] = {}

        self._created_instances: list[Any] = []
        self._initialized_instances: set[int] = set()

    def _track_instance(self, instance: Any):
        self._created_instances.append(instance)

    def _track_transient(self, instance, context):
        if context is not None:
            context.track_instance(instance)
        else:
            self._track_instance(instance)

    # -----------------------------------------
    # Register class-based providers
    # -----------------------------------------

    def register(
        self,
        token: object,
        implementation: type | None = None,
        scope: str | None = None,
    ):
        implementation = implementation or token

        if not inspect.isclass(implementation):
            raise TypeError("Implementation must be a class")

        self._validate_token(token)

        provider_scope = (
            scope
            or getattr(implementation, "__pynest_scope__", "singleton")
        )

        self._validate_scope(provider_scope)

        self._providers[token] = ProviderDefinition(
            token=token,
            implementation=implementation,
            scope=provider_scope,
        )

    # -----------------------------------------
    # Register factory-based providers
    # -----------------------------------------

    def register_factory(
        self,
        token: object,
        factory: Callable,
        inject: tuple = (),
        scope: str | None = None,
    ):
        if not callable(factory) or inspect.isclass(factory):
            raise TypeError("Factory must be a callable, not a class")

        self._validate_token(token)

        provider_scope = scope or "singleton"
        self._validate_scope(provider_scope)

        self._providers[token] = ProviderDefinition(
            token=token,
            factory=factory,
            inject=tuple(inject),
            scope=provider_scope,
        )

    # -----------------------------------------
    # Synchronous resolution
    # -----------------------------------------

    def resolve(
        self,
        token: object,
        context: ResolutionContext | None = None,
    ):
        return self._resolve(token, [], context)

    def _resolve(
        self,
        token: object,
        stack: list,
        context: ResolutionContext | None = None,
    ):

        definition = self._get_definition(token, stack)

        if definition.scope == "singleton":
            if token in self._singletons:
                return self._singletons[token]

        if definition.scope == "request":

            if context is None:
                raise DependencyResolutionException(
                    "Request-scoped provider requires a "
                    "ResolutionContext."
                )

            if context.contains(token):
                return context.get(token)

        if definition.factory is not None:

            if inspect.iscoroutinefunction(definition.factory):
                raise DependencyResolutionException(
                    f"Provider {token!r} uses an async factory. "
                    "Use await container.resolve_async(token)."
                )

            dependencies = [
                self._resolve(
                    dependency,
                    stack + [token],
                    context,
                )
                for dependency in definition.inject
            ]

            instance = definition.factory(*dependencies)

            if inspect.isawaitable(instance):
                close = getattr(instance, "close", None)

                if callable(close):
                    close()

                raise DependencyResolutionException(
                    f"Factory for {token!r} returned an awaitable. "
                    "Use await container.resolve_async(token)."
                )

        else:
            instance = self._create_instance(
                definition.implementation,
                stack + [token],
                context,
            )

        if definition.scope == "singleton":
            self._singletons[token] = instance
            self._track_instance(instance)

        elif definition.scope == "request":
            context.set(token, instance)

        else:
            self._track_transient(instance, context)

        return instance

    # -----------------------------------------
    # Asynchronous resolution
    # -----------------------------------------

    async def resolve_async(
        self,
        token: object,
        context: ResolutionContext | None = None,
    ):
        return await self._resolve_async(token, [], context)

    async def _resolve_async(
        self,
        token: object,
        stack: list,
        context: ResolutionContext | None = None,
    ):

        definition = self._get_definition(token, stack)

        if definition.scope == "singleton":
            if token in self._singletons:
                return self._singletons[token]

        if definition.scope == "request":

            if context is None:
                raise DependencyResolutionException(
                    "Request-scoped provider requires a "
                    "ResolutionContext."
                )

            if context.contains(token):
                return context.get(token)

        if definition.factory is not None:

            dependencies = []

            for dependency in definition.inject:
                resolved = await self._resolve_async(
                    dependency,
                    stack + [token],
                    context,
                )
                dependencies.append(resolved)

            instance = definition.factory(*dependencies)

            if inspect.isawaitable(instance):
                instance = await instance

        else:
            instance = await self._create_instance_async(
                definition.implementation,
                stack + [token],
                context,
            )

        if definition.scope == "singleton":
            self._singletons[token] = instance
            self._track_instance(instance)

        elif definition.scope == "request":
            context.set(token, instance)
            await context.initialize_instance(instance)

        else:
            self._track_transient(instance, context)

            if context is not None:
                await context.initialize_instance(instance)

        return instance

    # -----------------------------------------
    # Synchronous module-aware resolution
    # -----------------------------------------

    def resolve_with(
        self,
        token: object,
        dependency_resolver,
        context: ResolutionContext | None = None,
    ):
        return self._resolve_with(
            token,
            [],
            dependency_resolver,
            context,
        )

    def _resolve_with(
        self,
        token,
        stack,
        dependency_resolver,
        context: ResolutionContext | None = None,
    ):

        definition = self._get_definition(token, stack)

        if definition.scope == "singleton":
            if token in self._singletons:
                return self._singletons[token]

        if definition.scope == "request":

            if context is None:
                raise DependencyResolutionException(
                    "Request-scoped provider requires a "
                    "ResolutionContext."
                )

            if context.contains(token):
                return context.get(token)

        next_stack = stack + [token]

        if definition.factory is not None:

            if inspect.iscoroutinefunction(definition.factory):
                raise DependencyResolutionException(
                    f"Provider {token!r} uses an async factory. "
                    "Use resolve_async_with()."
                )

            dependencies = [
                dependency_resolver(dependency, next_stack)
                for dependency in definition.inject
            ]

            instance = definition.factory(*dependencies)

            if inspect.isawaitable(instance):
                close = getattr(instance, "close", None)

                if callable(close):
                    close()

                raise DependencyResolutionException(
                    f"Factory for {token!r} returned an awaitable. "
                    "Use resolve_async_with()."
                )

        else:
            instance = self._create_instance_with(
                definition.implementation,
                next_stack,
                dependency_resolver,
            )

        if definition.scope == "singleton":
            self._singletons[token] = instance
            self._track_instance(instance)

        elif definition.scope == "request":
            context.set(token, instance)

        else:
            self._track_transient(instance, context)

        return instance

    def _create_instance_with(
        self,
        cls: type,
        stack: list,
        dependency_resolver,
    ):

        signature = inspect.signature(cls.__init__)

        try:
            type_hints = get_type_hints(cls.__init__)
        except Exception as exc:
            raise DependencyResolutionException(
                f"Could not resolve type hints for {cls.__name__}"
            ) from exc

        dependencies = {}

        for name, parameter in signature.parameters.items():

            if name == "self":
                continue

            if parameter.kind in (
                inspect.Parameter.VAR_POSITIONAL,
                inspect.Parameter.VAR_KEYWORD,
            ):
                continue

            dependency = type_hints.get(
                name,
                parameter.annotation,
            )

            if dependency is inspect.Parameter.empty:

                if parameter.default is not inspect.Parameter.empty:
                    continue

                raise DependencyResolutionException(
                    f"Missing type annotation for "
                    f"{cls.__name__}.{name}"
                )

            if parameter.kind == inspect.Parameter.POSITIONAL_ONLY:
                raise DependencyResolutionException(
                    "Positional-only constructor arguments "
                    "are not supported"
                )

            dependencies[name] = dependency_resolver(
                dependency,
                stack,
            )

        return cls(**dependencies)

    # -----------------------------------------
    # Asynchronous module-aware resolution
    # -----------------------------------------

    async def resolve_async_with(
        self,
        token: object,
        dependency_resolver,
        context: ResolutionContext | None = None,
    ):
        return await self._resolve_async_with(
            token,
            [],
            dependency_resolver,
            context,
        )

    async def _resolve_async_with(
        self,
        token,
        stack,
        dependency_resolver,
        context: ResolutionContext | None = None,
    ):

        definition = self._get_definition(token, stack)

        if definition.scope == "singleton":
            if token in self._singletons:
                return self._singletons[token]

        if definition.scope == "request":

            if context is None:
                raise DependencyResolutionException(
                    "Request-scoped provider requires a "
                    "ResolutionContext."
                )

            if context.contains(token):
                return context.get(token)

        next_stack = stack + [token]

        if definition.factory is not None:

            dependencies = []

            for dependency in definition.inject:
                resolved = await dependency_resolver(
                    dependency,
                    next_stack,
                )
                dependencies.append(resolved)

            instance = definition.factory(*dependencies)

            if inspect.isawaitable(instance):
                instance = await instance

        else:
            instance = await self._create_instance_async_with(
                definition.implementation,
                next_stack,
                dependency_resolver,
            )

        if definition.scope == "singleton":
            self._singletons[token] = instance
            self._track_instance(instance)

        elif definition.scope == "request":
            context.set(token, instance)
            await context.initialize_instance(instance)

        else:
            self._track_transient(instance, context)

            if context is not None:
                await context.initialize_instance(instance)

        return instance

    async def _create_instance_async_with(
        self,
        cls: type,
        stack: list,
        dependency_resolver,
    ):

        signature = inspect.signature(cls.__init__)

        try:
            type_hints = get_type_hints(cls.__init__)
        except Exception as exc:
            raise DependencyResolutionException(
                f"Could not resolve type hints for {cls.__name__}"
            ) from exc

        dependencies = {}

        for name, parameter in signature.parameters.items():

            if name == "self":
                continue

            if parameter.kind in (
                inspect.Parameter.VAR_POSITIONAL,
                inspect.Parameter.VAR_KEYWORD,
            ):
                continue

            dependency = type_hints.get(
                name,
                parameter.annotation,
            )

            if dependency is inspect.Parameter.empty:

                if parameter.default is not inspect.Parameter.empty:
                    continue

                raise DependencyResolutionException(
                    f"Missing type annotation for "
                    f"{cls.__name__}.{name}"
                )

            if parameter.kind == inspect.Parameter.POSITIONAL_ONLY:
                raise DependencyResolutionException(
                    "Positional-only constructor arguments "
                    "are not supported"
                )

            dependencies[name] = await dependency_resolver(
                dependency,
                stack,
            )

        return cls(**dependencies)

    # -----------------------------------------
    # Synchronous constructor injection
    # -----------------------------------------

    def _create_instance(
        self,
        cls: type,
        stack: list,
        context: ResolutionContext | None = None,
    ):

        signature = inspect.signature(cls.__init__)

        try:
            type_hints = get_type_hints(cls.__init__)
        except Exception as exc:
            raise DependencyResolutionException(
                f"Could not resolve type hints for {cls.__name__}"
            ) from exc

        dependencies = {}

        for name, parameter in signature.parameters.items():

            if name == "self":
                continue

            if parameter.kind in (
                inspect.Parameter.VAR_POSITIONAL,
                inspect.Parameter.VAR_KEYWORD,
            ):
                continue

            dependency = type_hints.get(
                name,
                parameter.annotation,
            )

            if dependency is inspect.Parameter.empty:

                if parameter.default is not inspect.Parameter.empty:
                    continue

                raise DependencyResolutionException(
                    f"Missing type annotation for "
                    f"{cls.__name__}.{name}"
                )

            if parameter.kind == inspect.Parameter.POSITIONAL_ONLY:
                raise DependencyResolutionException(
                    "Positional-only constructor arguments "
                    "are not supported"
                )

            dependencies[name] = self._resolve(
                dependency,
                stack,
                context,
            )

        return cls(**dependencies)

    # -----------------------------------------
    # Asynchronous constructor injection
    # -----------------------------------------

    async def _create_instance_async(
        self,
        cls: type,
        stack: list,
        context: ResolutionContext | None = None,
    ):

        signature = inspect.signature(cls.__init__)

        try:
            type_hints = get_type_hints(cls.__init__)
        except Exception as exc:
            raise DependencyResolutionException(
                f"Could not resolve type hints for {cls.__name__}"
            ) from exc

        dependencies = {}

        for name, parameter in signature.parameters.items():

            if name == "self":
                continue

            if parameter.kind in (
                inspect.Parameter.VAR_POSITIONAL,
                inspect.Parameter.VAR_KEYWORD,
            ):
                continue

            dependency = type_hints.get(
                name,
                parameter.annotation,
            )

            if dependency is inspect.Parameter.empty:

                if parameter.default is not inspect.Parameter.empty:
                    continue

                raise DependencyResolutionException(
                    f"Missing type annotation for "
                    f"{cls.__name__}.{name}"
                )

            if parameter.kind == inspect.Parameter.POSITIONAL_ONLY:
                raise DependencyResolutionException(
                    "Positional-only constructor arguments "
                    "are not supported"
                )

            dependencies[name] = await self._resolve_async(
                dependency,
                stack,
                context,
            )

        return cls(**dependencies)

    # -----------------------------------------
    # Validation helpers
    # -----------------------------------------

    def _get_definition(self, token: object, stack: list):

        if token in stack:
            chain = " -> ".join(
                repr(item) for item in stack + [token]
            )

            raise CircularDependencyException(
                f"Circular dependency detected: {chain}"
            )

        definition = self._providers.get(token)

        if definition is None:
            raise ProviderNotFoundException(
                f"Provider not registered: {token!r}"
            )

        return definition

    def _validate_token(self, token: object):

        try:
            hash(token)
        except TypeError as exc:
            raise TypeError(
                "Provider token must be hashable"
            ) from exc

    def _validate_scope(self, scope: str):

        if scope not in self.ALLOWED_SCOPES:
            raise ValueError(
                f"Invalid provider scope: {scope}"
            )

    # -----------------------------------------
    # Lifecycle hooks
    # -----------------------------------------

    async def initialize(self):

        for instance in self._created_instances:

            instance_id = id(instance)

            if instance_id in self._initialized_instances:
                continue

            hook = getattr(instance, "on_init", None)

            if callable(hook):
                result = hook()

                if inspect.isawaitable(result):
                    await result

            self._initialized_instances.add(instance_id)

    async def shutdown(self):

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
