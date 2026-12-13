
import pytest
from pynest.core.exceptions import (
    ModuleDefinitionException,
    ModuleVisibilityException,
)

from pynest import (
    Container,
    Module,
    ModuleRegistry,
    Provider,
    DatabaseModule,
    DatabaseService,
    get_connection_token,
    get_database_service_token,
)
from pynest.core.exceptions import ModuleDefinitionException


class FakeDatabase:

    def __init__(self):
        self.connected = False
        self.closed = False
        self.queries = []

    async def query(self, statement):
        self.queries.append(statement)
        return {"statement": statement}

    async def close(self):
        self.closed = True


def create_database():
    return FakeDatabase()


def create_connected_database(client):
    client.connected = True


def disconnect_database(client):
    client.closed = True


@pytest.mark.asyncio
async def test_database_module_registers_connection():
    database = FakeDatabase()

    @Module(
        imports=[
            DatabaseModule.for_root(
                name="main",
                use_value=database,
            )
        ]
    )
    class AppModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)
    registry.register(AppModule)

    resolved = await registry.resolve_async(
        AppModule,
        get_connection_token("main"),
    )

    assert resolved is database


@pytest.mark.asyncio
async def test_database_service_is_injectable():
    database = FakeDatabase()

    @Module(
        imports=[
            DatabaseModule.for_root(
                name="main",
                use_value=database,
            )
        ]
    )
    class AppModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)
    registry.register(AppModule)

    service = await registry.resolve_async(
        AppModule,
        get_database_service_token("main"),
    )

    assert isinstance(service, DatabaseService)
    assert service.client is database
    assert service.name == "main"


@pytest.mark.asyncio
async def test_factory_based_connection():
    @Module(
        imports=[
            DatabaseModule.for_root(
                name="main",
                use_factory=create_database,
            )
        ]
    )
    class AppModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)
    registry.register(AppModule)

    database = await registry.resolve_async(
        AppModule,
        get_connection_token("main"),
    )

    assert isinstance(database, FakeDatabase)


@pytest.mark.asyncio
async def test_database_service_delegates_attributes():
    database = FakeDatabase()

    @Module(
        imports=[
            DatabaseModule.for_root(
                use_value=database,
            )
        ]
    )
    class AppModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)
    registry.register(AppModule)

    service = await registry.resolve_async(
        AppModule,
        get_database_service_token(),
    )

    result = await service.query("SELECT 1")

    assert result == {"statement": "SELECT 1"}


@pytest.mark.asyncio
async def test_database_connection_lifecycle():
    database = FakeDatabase()

    @Module(
        imports=[
            DatabaseModule.for_root(
                name="main",
                use_value=database,
                connect=create_connected_database,
                disconnect=disconnect_database,
            )
        ]
    )
    class AppModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)
    registry.register(AppModule)

    await registry.resolve_async(
        AppModule,
        get_database_service_token("main"),
    )

    await container.initialize()

    assert database.connected is True

    await container.shutdown()

    assert database.closed is True


@pytest.mark.asyncio
async def test_default_cleanup_closes_database():
    database = FakeDatabase()

    @Module(
        imports=[
            DatabaseModule.for_root(
                use_value=database,
            )
        ]
    )
    class AppModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)
    registry.register(AppModule)

    await registry.resolve_async(
        AppModule,
        get_database_service_token(),
    )

    await container.initialize()
    await container.shutdown()

    assert database.closed is True


@pytest.mark.asyncio
async def test_async_database_factory():
    async def create_database_async():
        return FakeDatabase()

    @Module(
        imports=[
            DatabaseModule.for_root_async(
                name="main",
                use_factory=create_database_async,
            )
        ]
    )
    class AppModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)
    registry.register(AppModule)

    database = await registry.resolve_async(
        AppModule,
        get_connection_token("main"),
    )

    assert isinstance(database, FakeDatabase)


@pytest.mark.asyncio
async def test_async_factory_with_dependencies():
    class Config:
        database_url = "test://database"

    def create_config():
        return Config()

    @Module(
        providers=[
            Provider(
                provide=Config,
                use_factory=create_config,
            )
        ],
        exports=[Config],
    )
    class ConfigModule:
        pass

    async def create_database_async(config: Config):
        assert config.database_url == "test://database"
        return FakeDatabase()

    @Module(
        imports=[
            DatabaseModule.for_root_async(
                name="main",
                use_factory=create_database_async,
                inject=(Config,),
                imports=(ConfigModule,),
            )
        ]
    )
    class AppModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)
    registry.register(AppModule)

    database = await registry.resolve_async(
        AppModule,
        get_connection_token("main"),
    )

    assert isinstance(database, FakeDatabase)


@pytest.mark.asyncio
async def test_multiple_named_connections():
    main_database = FakeDatabase()
    analytics_database = FakeDatabase()

    @Module(
        imports=[
            DatabaseModule.for_root(
                name="main",
                use_value=main_database,
            ),
            DatabaseModule.for_root(
                name="analytics",
                use_value=analytics_database,
            ),
        ]
    )
    class AppModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)
    registry.register(AppModule)

    main = await registry.resolve_async(
        AppModule,
        get_connection_token("main"),
    )

    analytics = await registry.resolve_async(
        AppModule,
        get_connection_token("analytics"),
    )

    assert main is main_database
    assert analytics is analytics_database
    assert main is not analytics


@pytest.mark.asyncio
async def test_named_database_services_are_distinct():
    @Module(
        imports=[
            DatabaseModule.for_root(
                name="main",
                use_value=FakeDatabase(),
            ),
            DatabaseModule.for_root(
                name="analytics",
                use_value=FakeDatabase(),
            ),
        ]
    )
    class AppModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)
    registry.register(AppModule)

    main = await registry.resolve_async(
        AppModule,
        get_database_service_token("main"),
    )

    analytics = await registry.resolve_async(
        AppModule,
        get_database_service_token("analytics"),
    )

    assert main is not analytics
    assert main.name == "main"
    assert analytics.name == "analytics"


@pytest.mark.asyncio
async def test_global_database_connection():
    @Module()
    class DatabaseConsumerModule:
        pass

    @Module(
        imports=[
            DatabaseModule.for_root(
                name="main",
                use_value=FakeDatabase(),
                is_global=True,
            ),
            DatabaseConsumerModule,
        ]
    )
    class AppModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)
    registry.register(AppModule)

    database = await registry.resolve_async(
        DatabaseConsumerModule,
        get_connection_token("main"),
    )

    assert isinstance(database, FakeDatabase)


@pytest.mark.asyncio
async def test_non_global_connection_is_not_visible():
    @Module()
    class DatabaseConsumerModule:
        pass

    @Module(
        imports=[
            DatabaseModule.for_root(
                name="main",
                use_value=FakeDatabase(),
            ),
            DatabaseConsumerModule,
        ]
    )
    class AppModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)
    registry.register(AppModule)

    with pytest.raises(ModuleVisibilityException):
        await registry.resolve_async(
            DatabaseConsumerModule,
            get_connection_token("main"),
        )


def test_invalid_empty_database_name():
    with pytest.raises(ValueError):
        DatabaseModule.for_root(
            name="",
            use_value=FakeDatabase(),
        )


def test_invalid_database_scope():
    with pytest.raises(ValueError):
        DatabaseModule.for_root(
            use_value=FakeDatabase(),
            scope="invalid",
        )


def test_database_module_requires_factory_or_value():
    with pytest.raises(ValueError):
        DatabaseModule.for_root()


def test_database_module_rejects_factory_and_value():
    with pytest.raises(ValueError):
        DatabaseModule.for_root(
            use_factory=create_database,
            use_value=FakeDatabase(),
        )


def test_database_module_rejects_invalid_connect_callback():
    with pytest.raises(TypeError):
        DatabaseModule.for_root(
            use_value=FakeDatabase(),
            connect="not callable",
        )


def test_database_module_rejects_invalid_disconnect_callback():
    with pytest.raises(TypeError):
        DatabaseModule.for_root(
            use_value=FakeDatabase(),
            disconnect="not callable",
        )


def test_connection_tokens_are_stable():
    assert (
        get_connection_token("main")
        == get_connection_token("main")
    )

    assert (
        get_database_service_token("main")
        == get_database_service_token("main")
    )


def test_connection_tokens_are_different_by_name():
    assert (
        get_connection_token("main")
        != get_connection_token("analytics")
    )


def test_connection_token_rejects_empty_name():
    with pytest.raises(ValueError):
        get_connection_token("")


def test_database_service_token_rejects_empty_name():
    with pytest.raises(ValueError):
        get_database_service_token("")


# -----------------------------------------
# Duplicate connection registration
# -----------------------------------------

def test_duplicate_named_database_connections_are_rejected():

    @Module(
        imports=[
            DatabaseModule.for_root(
                name="main",
                use_value=FakeDatabase(),
            ),
            DatabaseModule.for_root(
                name="main",
                use_value=FakeDatabase(),
            ),
        ]
    )
    class AppModule:
        pass

    registry = ModuleRegistry(Container())

    with pytest.raises(
        ModuleDefinitionException,
        match="Unique provider",
    ):
        registry.register(AppModule)


def test_duplicate_named_database_connections_across_imports():

    @Module(
        imports=[
            DatabaseModule.for_root(
                name="main",
                use_value=FakeDatabase(),
            )
        ]
    )
    class FirstDatabaseModule:
        pass

    @Module(
        imports=[
            DatabaseModule.for_root(
                name="main",
                use_value=FakeDatabase(),
            )
        ]
    )
    class SecondDatabaseModule:
        pass

    @Module(
        imports=[
            FirstDatabaseModule,
            SecondDatabaseModule,
        ]
    )
    class AppModule:
        pass

    registry = ModuleRegistry(Container())

    with pytest.raises(
        ModuleDefinitionException,
        match="Unique provider",
    ):
        registry.register(AppModule)


# -----------------------------------------
# Database lifecycle hardening
# -----------------------------------------

@pytest.mark.asyncio
async def test_database_service_cleanup_is_idempotent():

    class CountingDatabase:

        def __init__(self):
            self.close_count = 0

        async def close(self):
            self.close_count += 1

    database = CountingDatabase()
    service = DatabaseService(
        name="main",
        client=database,
    )

    await service.on_init()
    await service.on_destroy()
    await service.on_destroy()
    await service.close()

    assert database.close_count == 1


@pytest.mark.asyncio
async def test_failed_connection_initialization_attempts_cleanup():

    database = FakeDatabase()
    cleanup_called = False

    def failing_connect(client):
        raise RuntimeError("Connection failed")

    def cleanup(client):
        nonlocal cleanup_called
        cleanup_called = True
        client.closed = True

    service = DatabaseService(
        name="main",
        client=database,
        connect=failing_connect,
        disconnect=cleanup,
    )

    with pytest.raises(
        RuntimeError,
        match="Connection failed",
    ):
        await service.on_init()

    assert cleanup_called is True
    assert database.closed is True


@pytest.mark.asyncio
async def test_closed_database_service_cannot_be_reinitialized():

    database = FakeDatabase()
    service = DatabaseService(
        name="main",
        client=database,
    )

    await service.on_destroy()

    with pytest.raises(
        RuntimeError,
        match="already been closed",
    ):
        await service.on_init()
