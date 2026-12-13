
import pytest

from pynest.core.container import Container
from pynest.core.module_registry import ModuleRegistry
from pynest.database import get_connection_token
from pynest.decorators.module import Module
from pynest.integrations.mongodb import (
    MongoDBModule,
    get_mongodb_database_token,
    ping_mongodb,
)


class FakeDatabase:
    def __init__(self, name):
        self.name = name
        self.admin = FakeAdmin()


class FakeAdmin:
    def __init__(self, result=None):
        self.result = result or {"ok": 1}
        self.calls = []

    async def command(self, command):
        self.calls.append(command)
        return self.result



class FakeMongoClient:
    def __init__(self, *args, **kwargs):
        self.args = args
        self.options = kwargs
        self.closed = False
        self.databases = {}
        self.admin = FakeAdmin()

    def __getitem__(self, name):
        if name not in self.databases:
            self.databases[name] = FakeDatabase(name)

        return self.databases[name]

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
async def test_multiple_databases_share_one_client(fake_pymongo):
    module = MongoDBModule.for_root(
        uri="mongodb://localhost:27017",
        databases=("chatflow", "analytics", "logs"),
    )

    registry = create_registry(module)

    chatflow = await registry.resolve_async(
        module,
        get_mongodb_database_token("default", "chatflow"),
    )
    analytics = await registry.resolve_async(
        module,
        get_mongodb_database_token("default", "analytics"),
    )
    logs = await registry.resolve_async(
        module,
        get_mongodb_database_token("default", "logs"),
    )

    client = await registry.resolve_async(
        module,
        get_connection_token(),
    )

    assert chatflow is client["chatflow"]
    assert analytics is client["analytics"]
    assert logs is client["logs"]
    assert len(fake_pymongo) == 1


@pytest.mark.asyncio
async def test_same_database_provider_is_cached(fake_pymongo):
    module = MongoDBModule.for_root(
        uri="mongodb://localhost:27017",
        databases=("chatflow",),
    )

    registry = create_registry(module)

    first = await registry.resolve_async(
        module,
        get_mongodb_database_token("default", "chatflow"),
    )
    second = await registry.resolve_async(
        module,
        get_mongodb_database_token("default", "chatflow"),
    )

    assert first is second
    assert len(fake_pymongo) == 1


@pytest.mark.asyncio
async def test_named_connections_have_independent_clients(fake_pymongo):
    primary = MongoDBModule.for_root(
        name="primary",
        uri="mongodb://localhost:27017",
        databases=("users", "sessions"),
    )

    analytics = MongoDBModule.for_root(
        name="analytics",
        uri="mongodb://localhost:27018",
        databases=("reports",),
    )

    @Module(imports=(primary, analytics))
    class AppModule:
        pass

    registry = create_registry(AppModule)

    primary_users = await registry.resolve_async(
        AppModule,
        get_mongodb_database_token("primary", "users"),
    )
    primary_sessions = await registry.resolve_async(
        AppModule,
        get_mongodb_database_token("primary", "sessions"),
    )
    analytics_reports = await registry.resolve_async(
        AppModule,
        get_mongodb_database_token("analytics", "reports"),
    )

    assert primary_users is not primary_sessions
    assert primary_users.name == "users"
    assert primary_sessions.name == "sessions"
    assert analytics_reports.name == "reports"
    assert len(fake_pymongo) == 2


@pytest.mark.asyncio
async def test_ping_mongodb_uses_native_ping_command(fake_pymongo):
    module = MongoDBModule.for_root(
        uri="mongodb://localhost:27017",
    )

    registry = create_registry(module)
    client = await registry.resolve_async(
        module,
        get_connection_token(),
    )

    assert await ping_mongodb(client) is True


@pytest.mark.asyncio
async def test_ping_mongodb_rejects_failed_response():
    client = FakeMongoClient()
    database = FakeDatabase("admin")
    database.admin = FakeAdmin({"ok": 0})
    client.admin = database.admin

    with pytest.raises(RuntimeError, match="health check failed"):
        await ping_mongodb(client)


@pytest.mark.asyncio
async def test_ping_mongodb_rejects_invalid_response():
    class InvalidAdmin:
        async def command(self, command):
            return None

    client = FakeMongoClient()
    client.admin = InvalidAdmin()

    with pytest.raises(RuntimeError, match="invalid ping response"):
        await ping_mongodb(client)


def test_database_and_databases_cannot_be_combined():
    with pytest.raises(ValueError, match="either database or databases"):
        MongoDBModule.for_root(
            uri="mongodb://localhost:27017",
            database="chatflow",
            databases=("analytics",),
        )


def test_duplicate_database_names_are_rejected():
    with pytest.raises(ValueError, match="must be unique"):
        MongoDBModule.for_root(
            uri="mongodb://localhost:27017",
            databases=("chatflow", "chatflow"),
        )


def test_empty_database_names_are_rejected():
    with pytest.raises(ValueError, match="database names"):
        MongoDBModule.for_root(
            uri="mongodb://localhost:27017",
            databases=("chatflow", " "),
        )


def test_database_names_must_be_a_tuple():
    from pynest.integrations.mongodb.mongodb_module import (
        _validate_options,
    )
    from pynest.integrations.mongodb.mongodb_options import (
        MongoDBOptions,
    )

    with pytest.raises(TypeError, match="databases must be a tuple"):
        _validate_options(
            MongoDBOptions(
                uri="mongodb://localhost:27017",
                databases=["chatflow"],
            )
        )


def test_uri_cannot_be_repeated_in_client_options():
    with pytest.raises(ValueError, match="not client_options"):
        MongoDBModule.for_root(
            uri="mongodb://localhost:27017",
            client_options={"uri": "mongodb://localhost:27018"},
        )


def test_uri_and_host_cannot_be_combined():
    with pytest.raises(ValueError, match="Do not specify host"):
        MongoDBModule.for_root(
            uri="mongodb://localhost:27017",
            client_options={"host": "localhost"},
        )


@pytest.mark.asyncio
async def test_factory_uri_and_client_options_are_merged(fake_pymongo):
    async def get_config():
        return {
            "uri": "mongodb://localhost:27017",
            "serverSelectionTimeoutMS": 4000,
        }

    module = MongoDBModule.for_root_async(
        use_factory=get_config,
        client_options={"maxPoolSize": 15},
    )

    registry = create_registry(module)

    client = await registry.resolve_async(
        module,
        get_connection_token(),
    )

    assert client.args == ("mongodb://localhost:27017",)
    assert client.options == {
        "maxPoolSize": 15,
        "serverSelectionTimeoutMS": 4000,
    }


@pytest.mark.asyncio
async def test_factory_mapping_does_not_mutate_input(fake_pymongo):
    configuration = {
        "host": "localhost",
        "port": 27017,
        "serverSelectionTimeoutMS": 4000,
    }
    original = dict(configuration)

    module = MongoDBModule.for_root_async(
        use_factory=lambda: configuration,
        client_options={"maxPoolSize": 10},
    )

    registry = create_registry(module)

    client = await registry.resolve_async(
        module,
        get_connection_token(),
    )

    assert configuration == original
    assert client.options == {
        "maxPoolSize": 10,
        "host": "localhost",
        "port": 27017,
        "serverSelectionTimeoutMS": 4000,
    }


@pytest.mark.asyncio
async def test_global_module_supports_database_exports(fake_pymongo):
    module = MongoDBModule.for_root(
        uri="mongodb://localhost:27017",
        databases=("chatflow", "analytics"),
        is_global=True,
    )

    registry = create_registry(module)

    chatflow = await registry.resolve_async(
        module,
        get_mongodb_database_token("default", "chatflow"),
    )

    assert chatflow.name == "chatflow"
    assert any(
        getattr(registered, "__pynest_global__", False)
        for registered in registry.modules
    )


@pytest.mark.asyncio
async def test_client_is_closed_once_by_database_service(fake_pymongo):
    from pynest.database import get_database_service_token

    module = MongoDBModule.for_root(
        uri="mongodb://localhost:27017",
        databases=("chatflow", "analytics"),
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

    await service.on_destroy()
    await service.on_destroy()

    assert client.closed is True
    assert service._closed is True
