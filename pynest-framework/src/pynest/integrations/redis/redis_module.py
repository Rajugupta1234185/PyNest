import inspect
from collections.abc import Mapping
from typing import Any, Callable

from pynest.database import (
    DatabaseModule,
    get_connection_token,
)

from pynest.decorators.module import (
    DynamicModule,
    Module,
)

from pynest.integrations.redis.redis_options import RedisOptions


def _load_redis():
    """
    Load redis-py lazily.

    Redis remains an optional dependency of PyNest.
    """
    try:
        from redis.asyncio import Redis

        return Redis

    except ImportError as exc:
        raise ImportError(
            "The Redis integration requires redis-py 5.0 or newer. "
            'Install it with: pip install "pynest-framework[redis]"'
        ) from exc


def _validate_options(options: RedisOptions):

    if not isinstance(options.name, str) or not options.name.strip():
        raise ValueError(
            "Redis connection name must be a non-empty string."
        )

    if not isinstance(options.is_global, bool):
        raise TypeError(
            "is_global must be a boolean."
        )

    if options.url is not None:

        if not isinstance(options.url, str):
            raise TypeError(
                "Redis URL must be a string."
            )

        if not options.url.strip():
            raise ValueError(
                "Redis URL must be a non-empty string."
            )

    if options.use_factory is not None:

        if not callable(options.use_factory):
            raise TypeError(
                "use_factory must be callable."
            )

    if options.url is not None and options.use_factory is not None:
        raise ValueError(
            "Specify either url or use_factory, not both."
        )

    if options.url is None and options.use_factory is None:
        raise ValueError(
            "RedisModule requires url or use_factory."
        )

    if not isinstance(options.inject, tuple):
        raise TypeError(
            "inject must be a tuple."
        )

    if options.use_factory is None and options.inject:
        raise ValueError(
            "inject can only be used with use_factory."
        )

    if not isinstance(options.client_options, Mapping):
        raise TypeError(
            "client_options must be a mapping."
        )

    if "url" in options.client_options:
        raise ValueError(
            "Specify the Redis URL using url or the factory result, "
            "not client_options."
        )


def _create_client(configuration: Any, options: RedisOptions):
    """
    Create the native asynchronous Redis client.

    Supported factory results:

    1. Redis URL string.
    2. Mapping of Redis constructor options.
    3. Mapping containing a URL and additional client options.
    """
    Redis = _load_redis()

    client_options = dict(options.client_options)

    if isinstance(configuration, str):

        if not configuration.strip():
            raise ValueError(
                "Redis URL must be a non-empty string."
            )

        return Redis.from_url(
            configuration,
            **client_options,
        )

    if not isinstance(configuration, Mapping):
        raise TypeError(
            "Redis factory must return a URL string "
            "or a mapping of Redis client options."
        )

    dynamic_options = dict(configuration)

    if "url" in dynamic_options:

        url = dynamic_options.pop("url")

        if not isinstance(url, str) or not url.strip():
            raise ValueError(
                "Redis factory returned an invalid URL."
            )

        merged_options = {
            **client_options,
            **dynamic_options,
        }

        return Redis.from_url(
            url,
            **merged_options,
        )

    merged_options = {
        **client_options,
        **dynamic_options,
    }

    return Redis(**merged_options)


def _create_client_factory(options: RedisOptions):

    if options.url is not None:

        def create():
            return _create_client(
                options.url,
                options,
            )

        return create

    factory = options.use_factory

    def create(*dependencies):

        result = factory(*dependencies)

        if inspect.isawaitable(result):

            async def create_async():
                configuration = await result

                return _create_client(
                    configuration,
                    options,
                )

            return create_async()

        return _create_client(
            result,
            options,
        )

    return create


def _build_dynamic_module(
    options: RedisOptions,
    imports=(),
):
    _validate_options(options)

    connection_token = get_connection_token(options.name)

    client_factory = _create_client_factory(options)

    database_module = DatabaseModule.for_root_async(
        name=options.name,
        use_factory=client_factory,
        inject=options.inject,
        imports=tuple(imports),
        disconnect=lambda client: client.aclose(),
        is_global=False,
    )

    return DynamicModule(
        module=RedisModule,
        imports=(database_module,),
        exports=(connection_token,),
        global_module=options.is_global,
    )


@Module()
class RedisModule:

    @classmethod
    def for_root(
        cls,
        *,
        url: str,
        name: str = "default",
        client_options: dict[str, Any] | None = None,
        is_global: bool = False,
    ):

        options = RedisOptions(
            name=name,
            url=url,
            client_options=(
                client_options if client_options is not None else {}
            ),
            is_global=is_global,
        )

        return _build_dynamic_module(options)

    @classmethod
    def for_root_async(
        cls,
        *,
        use_factory: Callable,
        name: str = "default",
        inject: tuple = (),
        imports: tuple = (),
        client_options: dict[str, Any] | None = None,
        is_global: bool = False,
    ):

        options = RedisOptions(
            name=name,
            use_factory=use_factory,
            inject=tuple(inject),
            client_options=(
                client_options if client_options is not None else {}
            ),
            is_global=is_global,
        )

        return _build_dynamic_module(
            options,
            imports=imports,
        )


async def ping_redis(client) -> bool:
    """
    Verify Redis connectivity using the native PING command.

    This performs a real network operation and is not called
    automatically during module initialization.
    """
    result = await client.ping()

    if result not in (True, "PONG", b"PONG"):
        raise RuntimeError(
            "Redis health check failed."
        )

    return True