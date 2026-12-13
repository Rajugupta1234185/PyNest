
from collections.abc import Mapping
from typing import Any, Callable

from pynest.database import (
    DatabaseModule,
    get_connection_token,
)
from pynest.decorators.module import DynamicModule, Module, Provider

from pynest.integrations.mongodb.mongodb_options import MongoDBOptions
from pynest.integrations.mongodb.mongodb_tokens import (
    get_mongodb_database_token,
)


def _load_pymongo():
    try:
        from pymongo import AsyncMongoClient
        return AsyncMongoClient

    except ImportError as exc:
        raise ImportError(
            "The MongoDB integration requires PyMongo 4.13 or newer. "
            'Install it with: pip install "pynest-framework[mongodb]"'
        ) from exc


def _database_names(options: MongoDBOptions) -> tuple[str, ...]:
    if options.database is not None and options.databases:
        raise ValueError(
            "Specify either database or databases, not both."
        )

    if options.database is not None:
        names = (options.database,)
    else:
        names = options.databases

    if not isinstance(names, tuple):
        raise TypeError("databases must be a tuple.")

    for database in names:
        if not isinstance(database, str) or not database.strip():
            raise ValueError(
                "MongoDB database names must be non-empty strings."
            )

    if len(set(names)) != len(names):
        raise ValueError("MongoDB database names must be unique.")

    return names


def _validate_options(options: MongoDBOptions):
    if not isinstance(options.name, str) or not options.name.strip():
        raise ValueError(
            "MongoDB connection name must be a non-empty string."
        )

    if not isinstance(options.is_global, bool):
        raise TypeError("is_global must be a boolean.")

    if options.uri is not None:
        if not isinstance(options.uri, str):
            raise TypeError("uri must be a string.")

        if not options.uri.strip():
            raise ValueError("MongoDB URI must be a non-empty string.")

    if options.use_factory is not None and not callable(
        options.use_factory
    ):
        raise TypeError("use_factory must be callable.")

    if options.uri is not None and options.use_factory is not None:
        raise ValueError(
            "Specify either uri or use_factory, not both."
        )

    if options.uri is None and options.use_factory is None:
        raise ValueError(
            "MongoDBModule requires uri or use_factory."
        )

    if not isinstance(options.inject, tuple):
        raise TypeError("inject must be a tuple.")

    if options.use_factory is None and options.inject:
        raise ValueError(
            "inject can only be used with use_factory."
        )

    if not isinstance(options.client_options, Mapping):
        raise TypeError("client_options must be a mapping.")

    if "uri" in options.client_options:
        raise ValueError(
            "Specify the MongoDB URI using uri or the factory result, "
            "not client_options."
        )

    if options.uri is not None and "host" in options.client_options:
        raise ValueError(
            "Do not specify host in client_options when uri is provided."
        )

    _database_names(options)


def _create_client(configuration: Any, options: MongoDBOptions):
    AsyncMongoClient = _load_pymongo()
    client_options = dict(options.client_options)

    if isinstance(configuration, str):
        if not configuration.strip():
            raise ValueError(
                "MongoDB URI must be a non-empty string."
            )

        if "host" in client_options:
            raise ValueError(
                "Do not combine a MongoDB URI with a host option."
            )

        return AsyncMongoClient(
            configuration,
            **client_options,
        )

    if not isinstance(configuration, Mapping):
        raise TypeError(
            "MongoDB factory must return a URI string "
            "or a mapping of PyMongo client options."
        )

    dynamic_options = dict(configuration)

    if "uri" in dynamic_options:
        uri = dynamic_options.pop("uri")

        if not isinstance(uri, str) or not uri.strip():
            raise ValueError(
                "MongoDB factory returned an invalid URI."
            )

        merged_options = {
            **client_options,
            **dynamic_options,
        }

        if "host" in merged_options:
            raise ValueError(
                "Do not combine a MongoDB URI with a host option."
            )

        return AsyncMongoClient(uri, **merged_options)

    merged_options = {
        **client_options,
        **dynamic_options,
    }

    return AsyncMongoClient(**merged_options)


def _create_client_factory(options: MongoDBOptions):
    if options.uri is not None:

        def create():
            return _create_client(options.uri, options)

        return create

    factory = options.use_factory

    def create(*dependencies):
        result = factory(*dependencies)

        if hasattr(result, "__await__"):

            async def create_async():
                configuration = await result
                return _create_client(configuration, options)

            return create_async()

        return _create_client(result, options)

    return create


def _build_dynamic_module(
    options: MongoDBOptions,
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
        disconnect=lambda client: client.close(),
        is_global=False,
    )

    providers = []
    exports = [connection_token]

    for database_name in _database_names(options):
        database_token = get_mongodb_database_token(
            options.name,
            database_name,
        )

        providers.append(
            Provider(
                provide=database_token,
                use_factory=(
                    lambda client, db_name=database_name:
                    client[db_name]
                ),
                inject=(connection_token,),
            )
        )

        exports.append(database_token)

    return DynamicModule(
        module=MongoDBModule,
        imports=(database_module,),
        providers=tuple(providers),
        exports=tuple(exports),
        global_module=options.is_global,
    )


@Module()
class MongoDBModule:

    @classmethod
    def for_root(
        cls,
        *,
        uri: str | None = None,
        name: str = "default",
        database: str | None = None,
        databases: tuple[str, ...] = (),
        client_options: dict[str, Any] | None = None,
        is_global: bool = False,
    ):
        options = MongoDBOptions(
            name=name,
            uri=uri,
            database=database,
            databases=tuple(databases),
            client_options=dict(client_options or {}),
            is_global=is_global,
        )

        return _build_dynamic_module(options)

    @classmethod
    def for_root_async(
        cls,
        *,
        use_factory: Callable,
        name: str = "default",
        database: str | None = None,
        databases: tuple[str, ...] = (),
        inject: tuple = (),
        imports: tuple = (),
        client_options: dict[str, Any] | None = None,
        is_global: bool = False,
    ):
        options = MongoDBOptions(
            name=name,
            database=database,
            databases=tuple(databases),
            use_factory=use_factory,
            inject=tuple(inject),
            client_options=dict(client_options or {}),
            is_global=is_global,
        )

        return _build_dynamic_module(
            options,
            imports=imports,
        )


async def ping_mongodb(client) -> bool:
    """
    Verify MongoDB connectivity using the native ping command.

    This deliberately performs a real network operation. It is not
    called automatically during module initialization.
    """
    result = await client.admin.command("ping")

    if not isinstance(result, Mapping):
        raise RuntimeError("MongoDB returned an invalid ping response.")

    if result.get("ok") != 1:
        raise RuntimeError("MongoDB health check failed.")

    return True
