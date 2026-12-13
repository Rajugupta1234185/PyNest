import pytest

from pynest.core.container import Container
from pynest.core.module_registry import ModuleRegistry
from pynest.decorators.module import Module
from pynest.integrations.beanie import (
    BeanieModule,
    get_beanie_service_token,
)
from pynest.integrations.mongodb import (
    MongoDBModule,
    get_mongodb_client_token,
    get_mongodb_database_token,
)


class FakeDatabase:
    def __init__(self, name):
        self.name = name


class FakeMongoClient:
    def __init__(self, *args, **kwargs):
        self.args = args
        self.options = kwargs
        self.databases = {}
        self.closed = False

    def __getitem__(self, name):
        if name not in self.databases:
            self.databases[name] = FakeDatabase(name)

        return self.databases[name]

    async def close(self):
        self.closed = True


@pytest.fixture
def fake_pymongo(monkeypatch):
    import pymongo

    clients = []

    def create_client(*args, **kwargs):
        client = FakeMongoClient(*args, **kwargs)
        clients.append(client)
        return client

    monkeypatch.setattr(
        pymongo,
        "AsyncMongoClient",
        create_client,
    )

    return clients


class UserDocument:
    pass


class MessageDocument:
    pass


def create_modules(
    *,
    database="chatflow",
    connection_name="default",
    document_models=(UserDocument, MessageDocument),
):
    mongodb_module = MongoDBModule.for_root(
        name=connection_name,
        uri="mongodb://localhost:27017",
        database=database,
    )

    beanie_module = BeanieModule.for_root(
        database=database,
        connection_name=connection_name,
        document_models=document_models,
        imports=(mongodb_module,),
    )

    return mongodb_module, beanie_module


def create_registry(module):
    registry = ModuleRegistry(Container())
    registry.register(module)
    return registry


@pytest.mark.asyncio
async def test_beanie_service_receives_existing_mongodb_database(
    fake_pymongo,
):
    mongodb, beanie = create_modules()

    registry = create_registry(beanie)

    database = await registry.resolve_async(
        mongodb,
        get_mongodb_database_token("default", "chatflow"),
    )

    service = await registry.resolve_async(
        beanie,
        get_beanie_service_token("default", "chatflow"),
    )

    assert service.database is database
    assert service.database.name == "chatflow"
    assert len(fake_pymongo) == 1


@pytest.mark.asyncio
async def test_beanie_reuses_existing_mongodb_client(fake_pymongo):
    mongodb, beanie = create_modules()

    registry = create_registry(beanie)

    client = await registry.resolve_async(
        mongodb,
        get_mongodb_client_token(),
    )

    service = await registry.resolve_async(
        beanie,
        get_beanie_service_token(database="chatflow"),
    )

    assert service.database is client["chatflow"]
    assert len(fake_pymongo) == 1


@pytest.mark.asyncio
async def test_beanie_initializes_document_models(
    fake_pymongo,
    monkeypatch,
):
    import pynest.integrations.beanie.beanie_service as service_module

    calls = []

    async def fake_init_beanie(*, database, document_models):
        calls.append({
            "database": database,
            "document_models": document_models,
        })

    monkeypatch.setattr(
        service_module,
        "_load_init_beanie",
        lambda: fake_init_beanie,
    )

    mongodb, beanie = create_modules()
    registry = create_registry(beanie)

    service = await registry.resolve_async(
        beanie,
        get_beanie_service_token(database="chatflow"),
    )

    await service.on_init()

    assert len(calls) == 1
    assert calls[0]["database"] is service.database
    assert calls[0]["document_models"] == [
        UserDocument,
        MessageDocument,
    ]
    assert service._initialized is True


@pytest.mark.asyncio
async def test_beanie_initialization_is_idempotent(
    fake_pymongo,
    monkeypatch,
):
    import pynest.integrations.beanie.beanie_service as service_module

    calls = []

    async def fake_init_beanie(**kwargs):
        calls.append(kwargs)

    monkeypatch.setattr(
        service_module,
        "_load_init_beanie",
        lambda: fake_init_beanie,
    )

    _, beanie = create_modules()
    registry = create_registry(beanie)

    service = await registry.resolve_async(
        beanie,
        get_beanie_service_token(database="chatflow"),
    )

    await service.on_init()
    await service.on_init()

    assert len(calls) == 1


@pytest.mark.asyncio
async def test_beanie_supports_sync_initialization(
    fake_pymongo,
    monkeypatch,
):
    import pynest.integrations.beanie.beanie_service as service_module

    calls = []

    def fake_init_beanie(**kwargs):
        calls.append(kwargs)

    monkeypatch.setattr(
        service_module,
        "_load_init_beanie",
        lambda: fake_init_beanie,
    )

    _, beanie = create_modules()
    registry = create_registry(beanie)

    service = await registry.resolve_async(
        beanie,
        get_beanie_service_token(database="chatflow"),
    )

    await service.on_init()

    assert len(calls) == 1
    assert service._initialized is True


@pytest.mark.asyncio
async def test_beanie_initialization_failure_is_propagated(
    fake_pymongo,
    monkeypatch,
):
    import pynest.integrations.beanie.beanie_service as service_module

    async def failing_init(**kwargs):
        raise RuntimeError("Beanie initialization failed")

    monkeypatch.setattr(
        service_module,
        "_load_init_beanie",
        lambda: failing_init,
    )

    _, beanie = create_modules()
    registry = create_registry(beanie)

    service = await registry.resolve_async(
        beanie,
        get_beanie_service_token(database="chatflow"),
    )

    with pytest.raises(
        RuntimeError,
        match="Beanie initialization failed",
    ):
        await service.on_init()

    assert service._initialized is False


@pytest.mark.asyncio
async def test_beanie_does_not_close_shared_mongodb_client(
    fake_pymongo,
    monkeypatch,
):
    import pynest.integrations.beanie.beanie_service as service_module

    async def fake_init_beanie(**kwargs):
        pass

    monkeypatch.setattr(
        service_module,
        "_load_init_beanie",
        lambda: fake_init_beanie,
    )

    mongodb, beanie = create_modules()
    registry = create_registry(beanie)

    client = await registry.resolve_async(
        mongodb,
        get_mongodb_client_token(),
    )

    service = await registry.resolve_async(
        beanie,
        get_beanie_service_token(database="chatflow"),
    )

    await service.on_init()
    await service.on_destroy()

    assert service._closed is True
    assert client.closed is False


@pytest.mark.asyncio
async def test_named_mongodb_connection_is_supported(
    fake_pymongo,
    monkeypatch,
):
    import pynest.integrations.beanie.beanie_service as service_module

    async def fake_init_beanie(**kwargs):
        pass

    monkeypatch.setattr(
        service_module,
        "_load_init_beanie",
        lambda: fake_init_beanie,
    )

    _, beanie = create_modules(
        database="analytics",
        connection_name="analytics",
    )

    registry = create_registry(beanie)

    service = await registry.resolve_async(
        beanie,
        get_beanie_service_token("analytics", "analytics"),
    )

    assert service.connection_name == "analytics"
    assert service.database.name == "analytics"


@pytest.mark.asyncio
async def test_multiple_beanie_databases_are_independent(
    fake_pymongo,
):
    primary_mongodb = MongoDBModule.for_root(
        name="primary",
        uri="mongodb://localhost:27017/primary",
        database="primary_db",
    )

    analytics_mongodb = MongoDBModule.for_root(
        name="analytics",
        uri="mongodb://localhost:27017/analytics",
        database="analytics_db",
    )

    primary_beanie = BeanieModule.for_root(
        database="primary_db",
        connection_name="primary",
        document_models=(UserDocument,),
        imports=(primary_mongodb,),
    )

    analytics_beanie = BeanieModule.for_root(
        database="analytics_db",
        connection_name="analytics",
        document_models=(MessageDocument,),
        imports=(analytics_mongodb,),
    )

    @Module(imports=(primary_beanie, analytics_beanie))
    class AppModule:
        pass

    registry = create_registry(AppModule)

    primary = await registry.resolve_async(
        primary_beanie,
        get_beanie_service_token("primary", "primary_db"),
    )

    analytics = await registry.resolve_async(
        analytics_beanie,
        get_beanie_service_token("analytics", "analytics_db"),
    )

    assert primary.database.name == "primary_db"
    assert analytics.database.name == "analytics_db"
    assert primary.database is not analytics.database
    assert len(fake_pymongo) == 2


def test_beanie_requires_a_database():
    with pytest.raises(ValueError, match="database name"):
        BeanieModule.for_root(
            database=" ",
            document_models=(UserDocument,),
        )


def test_beanie_requires_document_models():
    with pytest.raises(ValueError, match="At least one"):
        BeanieModule.for_root(
            database="chatflow",
            document_models=(),
        )


def test_beanie_rejects_invalid_document_model():
    with pytest.raises(TypeError, match="class or import-path"):
        BeanieModule.for_root(
            database="chatflow",
            document_models=(123,),
        )


def test_beanie_rejects_empty_import_path():
    with pytest.raises(ValueError, match="import paths"):
        BeanieModule.for_root(
            database="chatflow",
            document_models=("",),
        )


def test_beanie_rejects_duplicate_models():
    with pytest.raises(ValueError, match="unique"):
        BeanieModule.for_root(
            database="chatflow",
            document_models=(UserDocument, UserDocument),
        )


def test_beanie_requires_non_empty_connection_name():
    with pytest.raises(ValueError, match="connection name"):
        BeanieModule.for_root(
            database="chatflow",
            connection_name=" ",
            document_models=(UserDocument,),
        )