
import inspect
from collections.abc import Mapping
from typing import Any, Callable

from pynest.decorators.module import DynamicModule, Module
from pynest.database import DatabaseModule, get_connection_token

from pynest.integrations.postgresql.postgresql_options import (
    PostgreSQLOptions,
)


def _load_asyncpg():
    try:
        import asyncpg
        return asyncpg

    except ImportError as exc:
        raise ImportError(
            "The PostgreSQL integration requires asyncpg. "
            'Install it with: pip install "pynest-framework[postgresql]"'
        ) from exc


def _validate_options(options: PostgreSQLOptions):
    if not isinstance(options.name, str) or not options.name.strip():
        raise ValueError(
            "PostgreSQL connection name must be a non-empty string."
        )

    if not isinstance(options.is_global, bool):
        raise TypeError("is_global must be a boolean.")

    if options.dsn is not None and not isinstance(options.dsn, str):
        raise TypeError("dsn must be a string.")

    if options.dsn is not None and not options.dsn.strip():
        raise ValueError("dsn must be a non-empty string.")

    if options.use_factory is not None and not callable(
        options.use_factory
    ):
        raise TypeError("use_factory must be callable.")

    if options.dsn is not None and options.use_factory is not None:
        raise ValueError(
            "Specify either dsn or use_factory, not both."
        )

    if options.dsn is None and options.use_factory is None:
        raise ValueError(
            "PostgreSQLModule requires dsn or use_factory."
        )

    if not isinstance(options.inject, tuple):
        raise TypeError("inject must be a tuple.")

    if options.use_factory is None and options.inject:
        raise ValueError(
            "inject can only be used with use_factory."
        )

    if not isinstance(options.options, Mapping):
        raise TypeError("options must be a mapping.")

    if "dsn" in options.options and options.dsn is not None:
        raise ValueError(
            "Specify dsn either as the dsn argument or inside options, not both."
        )


def _create_pool(configuration: Any, options: PostgreSQLOptions):
    if isinstance(configuration, str):
        if not configuration.strip():
            raise ValueError(
                "PostgreSQL DSN must be a non-empty string."
            )

        dynamic_options = {"dsn": configuration}

    elif isinstance(configuration, Mapping):
        dynamic_options = dict(configuration)

    else:
        raise TypeError(
            "PostgreSQL configuration factory must return "
            "a DSN string or a mapping of asyncpg options."
        )

    pool_options = {
        **dict(options.options),
        **dynamic_options,
    }

    if "dsn" in pool_options:
        dsn = pool_options["dsn"]

        if not isinstance(dsn, str) or not dsn.strip():
            raise ValueError(
                "PostgreSQL DSN must be a non-empty string."
            )

    asyncpg = _load_asyncpg()

    return asyncpg.create_pool(**pool_options)


def _create_pool_factory(options: PostgreSQLOptions):
    if options.dsn is not None:

        def create():
            return _create_pool(options.dsn, options)

        return create

    factory = options.use_factory

    if inspect.iscoroutinefunction(factory):

        async def create(*dependencies):
            configuration = await factory(*dependencies)
            return await _create_pool(
                configuration,
                options,
            )

        return create

    def create(*dependencies):
        result = factory(*dependencies)

        if inspect.isawaitable(result):

            async def create_async():
                configuration = await result
                return await _create_pool(
                    configuration,
                    options,
                )

            return create_async()

        return _create_pool(result, options)

    return create


def _build_dynamic_module(
    options: PostgreSQLOptions,
    imports=(),
):
    _validate_options(options)

    connection_token = get_connection_token(options.name)

    pool_factory = _create_pool_factory(options)

    database_module = DatabaseModule.for_root_async(
        name=options.name,
        use_factory=pool_factory,
        inject=options.inject,
        imports=tuple(imports),
        disconnect=lambda pool: pool.close(),
        is_global=False,
    )

    return DynamicModule(
        module=PostgreSQLModule,
        imports=(database_module,),
        providers=(),
        exports=(connection_token,),
        global_module=options.is_global,
    )


@Module()
class PostgreSQLModule:

    @classmethod
    def for_root(
        cls,
        *,
        dsn: str | None = None,
        name: str = "default",
        options: dict[str, Any] | None = None,
        is_global: bool = False,
    ):
        configuration = PostgreSQLOptions(
            name=name,
            dsn=dsn,
            options=dict(options or {}),
            is_global=is_global,
        )

        return _build_dynamic_module(configuration)

    @classmethod
    def for_root_async(
        cls,
        *,
        use_factory: Callable,
        name: str = "default",
        inject: tuple = (),
        imports: tuple = (),
        options: dict[str, Any] | None = None,
        is_global: bool = False,
    ):
        configuration = PostgreSQLOptions(
            name=name,
            use_factory=use_factory,
            inject=tuple(inject),
            options=dict(options or {}),
            is_global=is_global,
        )

        return _build_dynamic_module(
            configuration,
            imports=imports,
        )
