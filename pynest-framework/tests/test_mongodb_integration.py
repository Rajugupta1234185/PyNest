
import pytest

from pynest.core.container import Container
from pynest.core.module_registry import ModuleRegistry
from pynest.database import (
    get_connection_token,
    get_database_service_token,
)
from pynest.decorators.module import Module, Provider
from pynest.integrations.mongodb import (
    MongoDBModule,
    get_mongodb_client_token,
    get_mongodb_database_token,
)


CONFIG_TOKEN = "TEST_MONGODB_CONFIG"


class FakeDatabase:
    def __init__(self, name):
        self.name = name

    def __getitem__(self, collection):
        return f"{self.name}.{collection}"


class FakeMongoClient:
    def __init__(self, *args, **kwargs):
        self.args = args
        self.options = kwargs
        self.closed = False

    def __getitem__(self, database):
        return FakeDatabase(database)

    async def close(self):
        self.closed = True


@pytest.fixture
def fake_pymongo(monkeypatch):
    import pymongo

    created = []

    def create_client(*args, **kwargs):
        client = FakeMongoClient(*args, **kwargs)
        created.append(client)
        return client

    monkeypatch.setattr(
        pymongo,
        "AsyncMongoClient",
        create_client,
    )

    return created


def create_registry(module):
    registry = ModuleRegistry(Container())
    registry.register(module)
    return registry


@pytest.mark.asyncio
async def test_mongodb_client_is_registered_and_injected(fake_pymongo):
    module = MongoDBModule.for_root(
        uri="mongodb://localhost:27017",
    )

    registry = create_registry(module)

    client = await registry.resolve_async(
        module,
        get_mongodb_client_token(),
    )

    assert isinstance(client, FakeMongoClient)
    assert client.args == ("mongodb://localhost:27017",)


@pytest.mark.asyncio
async def test_client_options_are_forwarded(fake_pymongo):
    module = MongoDBModule.for_root(
        uri="mongodb://localhost:27017",
        client_options={
            "serverSelectionTimeoutMS": 5000,
            "maxPoolSize": 20,
            "retryWrites": True,
        },
    )

    registry = create_registry(module)

    client = await registry.resolve_async(
        module,
        get_connection_token(),
    )

    assert client.options == {
        "serverSelectionTimeoutMS": 5000,
        "maxPoolSize": 20,
        "retryWrites": True,
    }


@pytest.mark.asyncio
async def test_database_provider_is_available(fake_pymongo):
    module = MongoDBModule.for_root(
        uri="mongodb://localhost:27017",
        database="chatflow",
    )

    registry = create_registry(module)

    database = await registry.resolve_async(
        module,
        get_mongodb_database_token(
            "default",
            "chatflow",
        ),
    )

    assert isinstance(database, FakeDatabase)
    assert database.name == "chatflow"


@pytest.mark.asyncio
async def test_database_exposes_native_collection_access(fake_pymongo):
    module = MongoDBModule.for_root(
        uri="mongodb://localhost:27017",
        database="chatflow",
    )

    registry = create_registry(module)

    database = await registry.resolve_async(
        module,
        get_mongodb_database_token("default", "chatflow"),
    )

    assert database["users"] == "chatflow.users"


@pytest.mark.asyncio
async def test_database_service_owns_client_lifecycle(fake_pymongo):
    module = MongoDBModule.for_root(
        uri="mongodb://localhost:27017",
    )

    registry = create_registry(module)

    client = await registry.resolve_async(
        module,
        get_connection_token(),
    )

    database_module = module.imports[0]

    service = await registry.resolve_async(
        database_module,
        get_database_service_token(),
    )

    assert service.client is client
    assert client.closed is False

    await service.on_destroy()

    assert client.closed is True
    assert service._closed is True


@pytest.mark.asyncio
async def test_async_factory_can_provide_uri(fake_pymongo):
    async def get_uri():
        return "mongodb://localhost:27017/asyncdb"

    module = MongoDBModule.for_root_async(
        use_factory=get_uri,
    )

    registry = create_registry(module)

    client = await registry.resolve_async(
        module,
        get_connection_token(),
    )

    assert client.args == (
        "mongodb://localhost:27017/asyncdb",
    )


@pytest.mark.asyncio
async def test_factory_can_return_client_options(fake_pymongo):
    async def get_options():
        return {
            "host": "localhost",
            "port": 27017,
            "username": "test_user",
            "password": "test_password",
            "serverSelectionTimeoutMS": 5000,
        }

    module = MongoDBModule.for_root_async(
        use_factory=get_options,
    )

    registry = create_registry(module)

    client = await registry.resolve_async(
        module,
        get_connection_token(),
    )

    assert client.options == {
        "host": "localhost",
        "port": 27017,
        "username": "test_user",
        "password": "test_password",
        "serverSelectionTimeoutMS": 5000,
    }


@pytest.mark.asyncio
async def test_factory_can_receive_injected_dependencies(fake_pymongo):
    @Module(
        providers=(
            Provider(
                provide=CONFIG_TOKEN,
                use_value="mongodb://localhost:27017/injected",
            ),
        ),
        exports=(CONFIG_TOKEN,),
    )
    class ConfigModule:
        pass

    async def get_uri(uri):
        return uri

    module = MongoDBModule.for_root_async(
        use_factory=get_uri,
        inject=(CONFIG_TOKEN,),
        imports=(ConfigModule,),
    )

    registry = create_registry(module)

    client = await registry.resolve_async(
        module,
        get_connection_token(),
    )

    assert client.args == (
        "mongodb://localhost:27017/injected",
    )


@pytest.mark.asyncio
async def test_sync_factory_is_supported(fake_pymongo):
    def get_uri():
        return "mongodb://localhost:27017/syncdb"

    module = MongoDBModule.for_root_async(
        use_factory=get_uri,
    )

    registry = create_registry(module)

    client = await registry.resolve_async(
        module,
        get_connection_token(),
    )

    assert client.args == (
        "mongodb://localhost:27017/syncdb",
    )


@pytest.mark.asyncio
async def test_named_mongodb_connections_are_supported(fake_pymongo):
    module = MongoDBModule.for_root(
        name="analytics",
        uri="mongodb://localhost:27017/analytics",
        database="reports",
    )

    registry = create_registry(module)

    client = await registry.resolve_async(
        module,
        get_mongodb_client_token("analytics"),
    )

    database = await registry.resolve_async(
        module,
        get_mongodb_database_token("analytics", "reports"),
    )

    assert client.args == (
        "mongodb://localhost:27017/analytics",
    )
    assert database.name == "reports"


@pytest.mark.asyncio
async def test_multiple_mongodb_connections_are_independent(fake_pymongo):
    primary = MongoDBModule.for_root(
        name="primary",
        uri="mongodb://localhost:27017/primary",
        database="primary_db",
    )

    analytics = MongoDBModule.for_root(
        name="analytics",
        uri="mongodb://localhost:27017/analytics",
        database="analytics_db",
    )

    @Module(imports=(primary, analytics))
    class AppModule:
        pass

    registry = create_registry(AppModule)

    primary_client = await registry.resolve_async(
        AppModule,
        get_mongodb_client_token("primary"),
    )

    analytics_client = await registry.resolve_async(
        AppModule,
        get_mongodb_client_token("analytics"),
    )

    assert primary_client is not analytics_client
    assert len(fake_pymongo) == 2


def test_invalid_connection_name_is_rejected():
    with pytest.raises(ValueError, match="connection name"):
        MongoDBModule.for_root(
            name=" ",
            uri="mongodb://localhost:27017",
        )


def test_empty_uri_is_rejected():
    with pytest.raises(ValueError, match="non-empty string"):
        MongoDBModule.for_root(
            uri=" ",
        )


def test_missing_uri_and_factory_are_rejected():
    from pynest.integrations.mongodb.mongodb_module import (
        _validate_options,
    )
    from pynest.integrations.mongodb.mongodb_options import (
        MongoDBOptions,
    )

    with pytest.raises(ValueError, match="requires uri or use_factory"):
        _validate_options(MongoDBOptions())


def test_uri_and_factory_cannot_both_be_provided():
    from pynest.integrations.mongodb.mongodb_module import (
        _validate_options,
    )
    from pynest.integrations.mongodb.mongodb_options import (
        MongoDBOptions,
    )

    with pytest.raises(ValueError, match="either uri or use_factory"):
        _validate_options(
            MongoDBOptions(
                uri="mongodb://localhost:27017",
                use_factory=lambda: "mongodb://localhost:27017",
            )
        )


def test_invalid_database_name_is_rejected():
    with pytest.raises(ValueError, match="database name"):
        MongoDBModule.for_root(
            uri="mongodb://localhost:27017",
            database=" ",
        )


def test_client_options_must_be_a_mapping():
    from pynest.integrations.mongodb.mongodb_module import (
        _validate_options,
    )
    from pynest.integrations.mongodb.mongodb_options import (
        MongoDBOptions,
    )

    with pytest.raises(TypeError, match="client_options must be a mapping"):
        _validate_options(
            MongoDBOptions(
                uri="mongodb://localhost:27017",
                client_options="invalid",
            )
        )
