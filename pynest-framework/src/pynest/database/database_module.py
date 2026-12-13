
import inspect
from typing import Any, Callable

from pynest.decorators.module import (
    DynamicModule,
    Module,
    Provider,
)

from pynest.database.database_options import (
    DatabaseOptions,
    _UNSET,
)

from pynest.database.database_service import DatabaseService

from pynest.database.database_tokens import (
    get_connection_token,
    get_database_service_token,
)


_ALLOWED_SCOPES = {
    "singleton",
    "transient",
    "request",
}


def _validate_options(options: DatabaseOptions):

    if not isinstance(options.name, str) or not options.name.strip():
        raise ValueError(
            "Database connection name must be a non-empty string."
        )

    if options.scope not in _ALLOWED_SCOPES:
        raise ValueError(
            f"Invalid database connection scope: {options.scope!r}"
        )

    if not isinstance(options.is_global, bool):
        raise ValueError(
            "is_global must be a boolean."
        )

    if options.use_factory is not None:
        if not callable(options.use_factory):
            raise TypeError(
                "use_factory must be callable."
            )

    if (
        options.use_value is not _UNSET
        and options.use_factory is not None
    ):
        raise ValueError(
            "Specify either use_factory or use_value, not both."
        )

    if (
        options.use_value is _UNSET
        and options.use_factory is None
    ):
        raise ValueError(
            "DatabaseModule requires use_factory or use_value."
        )

    if options.connect is not None:
        if not callable(options.connect):
            raise TypeError(
                "connect must be callable."
            )

    if options.disconnect is not None:
        if not callable(options.disconnect):
            raise TypeError(
                "disconnect must be callable."
            )

    if not isinstance(options.inject, tuple):
        raise TypeError(
            "inject must be a tuple."
        )

    if options.use_value is not _UNSET and options.inject:
        raise ValueError(
            "inject cannot be used with use_value."
        )


def _create_service_factory(options: DatabaseOptions):

    if options.use_value is not _UNSET:

        def create_service():
            return DatabaseService(
                name=options.name,
                client=options.use_value,
                connect=options.connect,
                disconnect=options.disconnect,
            )

        return create_service

    factory = options.use_factory

    if inspect.iscoroutinefunction(factory):

        async def create_service(*dependencies):
            client = await factory(*dependencies)

            return DatabaseService(
                name=options.name,
                client=client,
                connect=options.connect,
                disconnect=options.disconnect,
            )

        return create_service

    def create_service(*dependencies):
        client = factory(*dependencies)

        if inspect.isawaitable(client):

            async def create_async_service():
                resolved_client = await client

                return DatabaseService(
                    name=options.name,
                    client=resolved_client,
                    connect=options.connect,
                    disconnect=options.disconnect,
                )

            return create_async_service()

        return DatabaseService(
            name=options.name,
            client=client,
            connect=options.connect,
            disconnect=options.disconnect,
        )

    return create_service


def _build_dynamic_module(
    options: DatabaseOptions,
    imports=(),
):
    _validate_options(options)

    service_token = get_database_service_token(options.name)
    connection_token = get_connection_token(options.name)

    service_provider = Provider(
        provide=service_token,
        use_factory=_create_service_factory(options),
        inject=options.inject,
        scope=options.scope,
    )

    def get_connection(service):
        return service.client

    connection_provider = Provider(
        provide=connection_token,
        use_factory=get_connection,
        inject=(service_token,),
        scope=options.scope,
    )

    return DynamicModule(
        module=DatabaseModule,
        providers=(
            service_provider,
            connection_provider,
        ),
        imports=tuple(imports),
        exports=(
            service_token,
            connection_token,
        ),
        global_module=options.is_global,
    )


@Module()
class DatabaseModule:

    @classmethod
    def for_root(
        cls,
        *,
        name: str = "default",
        use_factory: Callable | None = None,
        use_value: Any = _UNSET,
        inject: tuple = (),
        connect: Callable | None = None,
        disconnect: Callable | None = None,
        scope: str = "singleton",
        is_global: bool = False,
    ):

        options = DatabaseOptions(
            name=name,
            use_factory=use_factory,
            use_value=use_value,
            inject=tuple(inject),
            connect=connect,
            disconnect=disconnect,
            scope=scope,
            is_global=is_global,
        )

        return _build_dynamic_module(options)

    @classmethod
    def for_root_async(
        cls,
        *,
        name: str = "default",
        use_factory: Callable,
        inject: tuple = (),
        imports: tuple = (),
        connect: Callable | None = None,
        disconnect: Callable | None = None,
        scope: str = "singleton",
        is_global: bool = False,
    ):

        options = DatabaseOptions(
            name=name,
            use_factory=use_factory,
            inject=tuple(inject),
            connect=connect,
            disconnect=disconnect,
            scope=scope,
            is_global=is_global,
        )

        return _build_dynamic_module(
            options,
            imports=imports,
        )
