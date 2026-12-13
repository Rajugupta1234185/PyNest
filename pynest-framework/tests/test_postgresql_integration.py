
import pytest

from pynest.core.container import Container
from pynest.core.module_registry import ModuleRegistry
from pynest.database import (
    get_connection_token,
    get_database_service_token,
)
from pynest.decorators.module import Module, Provider
from pynest.integrations.postgresql import PostgreSQLModule


CONFIG_TOKEN = "TEST_POSTGRES_CONFIG"


class FakePool:
    def __init__(self):
        self.closed = False

    async def close(self):
        self.closed = True

    def acquire(self):
        return "native-acquire"

    def get_size(self):
        return 5


def create_registry(module):
    registry = ModuleRegistry(Container())
    registry.register(module)
    return registry


@pytest.fixture
def fake_asyncpg(monkeypatch):
    import asyncpg

    created = []

    async def create_pool(**kwargs):
        pool = FakePool()
        pool.received_options = kwargs
        created.append(pool)
        return pool

    monkeypatch.setattr(asyncpg, "create_pool", create_pool)

    return created


@pytest.mark.asyncio
async def test_postgresql_pool_is_registered_and_injected(fake_asyncpg):
    module = PostgreSQLModule.for_root(
        dsn="postgresql://localhost/testdb",
    )
    registry = create_registry(module)

    pool = await registry.resolve_async(
        module,
        get_connection_token(),
    )

    assert isinstance(pool, FakePool)
    assert pool.received_options["dsn"] == (
        "postgresql://localhost/testdb"
    )


@pytest.mark.asyncio
async def test_pool_options_are_forwarded_to_asyncpg(fake_asyncpg):
    module = PostgreSQLModule.for_root(
        dsn="postgresql://localhost/testdb",
        options={
            "min_size": 2,
            "max_size": 15,
            "command_timeout": 30,
        },
    )
    registry = create_registry(module)

    pool = await registry.resolve_async(
        module,
        get_connection_token(),
    )

    assert pool.received_options == {
        "dsn": "postgresql://localhost/testdb",
        "min_size": 2,
        "max_size": 15,
        "command_timeout": 30,
    }


@pytest.mark.asyncio
async def test_native_pool_api_is_exposed(fake_asyncpg):
    module = PostgreSQLModule.for_root(
        dsn="postgresql://localhost/testdb",
    )
    registry = create_registry(module)

    pool = await registry.resolve_async(
        module,
        get_connection_token(),
    )

    assert pool.acquire() == "native-acquire"
    assert pool.get_size() == 5


@pytest.mark.asyncio
async def test_database_service_owns_pool_lifecycle(fake_asyncpg):
    module = PostgreSQLModule.for_root(
        dsn="postgresql://localhost/testdb",
    )
    registry = create_registry(module)

    pool = await registry.resolve_async(
        module,
        get_connection_token(),
    )

    database_module = module.imports[0]

    service = await registry.resolve_async(
        database_module,
        get_database_service_token(),
    )

    assert service.client is pool
    assert pool.closed is False

    await service.on_destroy()

    assert pool.closed is True
    assert service._closed is True


@pytest.mark.asyncio
async def test_async_factory_can_provide_dsn(fake_asyncpg):
    async def get_dsn():
        return "postgresql://localhost/asyncdb"

    module = PostgreSQLModule.for_root_async(
        use_factory=get_dsn,
    )
    registry = create_registry(module)

    pool = await registry.resolve_async(
        module,
        get_connection_token(),
    )

    assert pool.received_options["dsn"] == (
        "postgresql://localhost/asyncdb"
    )


@pytest.mark.asyncio
async def test_factory_can_return_connection_options(fake_asyncpg):
    async def get_options():
        return {
            "host": "localhost",
            "port": 5432,
            "user": "test_user",
            "password": "test_password",
            "database": "test_db",
        }

    module = PostgreSQLModule.for_root_async(
        use_factory=get_options,
        options={
            "min_size": 2,
            "max_size": 10,
        },
    )
    registry = create_registry(module)

    pool = await registry.resolve_async(
        module,
        get_connection_token(),
    )

    assert pool.received_options == {
        "host": "localhost",
        "port": 5432,
        "user": "test_user",
        "password": "test_password",
        "database": "test_db",
        "min_size": 2,
        "max_size": 10,
    }


@pytest.mark.asyncio
async def test_factory_can_receive_injected_dependencies(fake_asyncpg):
    @Module(
        providers=(
            Provider(
                provide=CONFIG_TOKEN,
                use_value="postgresql://localhost/injected_db",
            ),
        ),
        exports=(CONFIG_TOKEN,),
    )
    class ConfigModule:
        pass

    async def get_dsn(dsn):
        return dsn

    module = PostgreSQLModule.for_root_async(
        use_factory=get_dsn,
        inject=(CONFIG_TOKEN,),
        imports=(ConfigModule,),
    )
    registry = create_registry(module)

    pool = await registry.resolve_async(
        module,
        get_connection_token(),
    )

    assert pool.received_options["dsn"] == (
        "postgresql://localhost/injected_db"
    )


@pytest.mark.asyncio
async def test_named_postgresql_connections_are_supported(fake_asyncpg):
    module = PostgreSQLModule.for_root(
        name="analytics",
        dsn="postgresql://localhost/analytics",
    )
    registry = create_registry(module)

    pool = await registry.resolve_async(
        module,
        get_connection_token("analytics"),
    )

    assert isinstance(pool, FakePool)
    assert pool.received_options["dsn"] == (
        "postgresql://localhost/analytics"
    )


@pytest.mark.asyncio
async def test_multiple_postgresql_connections_are_independent(fake_asyncpg):
    primary = PostgreSQLModule.for_root(
        name="primary",
        dsn="postgresql://localhost/primary",
    )
    analytics = PostgreSQLModule.for_root(
        name="analytics",
        dsn="postgresql://localhost/analytics",
    )

    @Module(imports=(primary, analytics))
    class AppModule:
        pass

    registry = create_registry(AppModule)

    primary_pool = await registry.resolve_async(
        AppModule,
        get_connection_token("primary"),
    )
    analytics_pool = await registry.resolve_async(
        AppModule,
        get_connection_token("analytics"),
    )

    assert primary_pool is not analytics_pool
    assert len(fake_asyncpg) == 2


@pytest.mark.asyncio
async def test_global_module_option_is_preserved(fake_asyncpg):
    module = PostgreSQLModule.for_root(
        dsn="postgresql://localhost/globaldb",
        is_global=True,
    )
    registry = create_registry(module)

    assert any(
        getattr(registered, "__pynest_global__", False)
        for registered in registry.modules
    )


def test_invalid_empty_connection_name_is_rejected():
    with pytest.raises(ValueError, match="connection name"):
        PostgreSQLModule.for_root(
            name=" ",
            dsn="postgresql://localhost/testdb",
        )


def test_missing_dsn_and_factory_are_rejected():
    from pynest.integrations.postgresql.postgresql_module import (
        _validate_options,
    )
    from pynest.integrations.postgresql.postgresql_options import (
        PostgreSQLOptions,
    )

    with pytest.raises(ValueError, match="requires dsn or use_factory"):
        _validate_options(PostgreSQLOptions())


def test_dsn_and_factory_cannot_both_be_provided():
    from pynest.integrations.postgresql.postgresql_module import (
        _validate_options,
    )
    from pynest.integrations.postgresql.postgresql_options import (
        PostgreSQLOptions,
    )

    with pytest.raises(ValueError, match="either dsn or use_factory"):
        _validate_options(
            PostgreSQLOptions(
                dsn="postgresql://localhost/testdb",
                use_factory=lambda: "postgresql://localhost/testdb",
            )
        )


def test_options_must_be_a_mapping():
    from pynest.integrations.postgresql.postgresql_module import (
        _validate_options,
    )
    from pynest.integrations.postgresql.postgresql_options import (
        PostgreSQLOptions,
    )

    with pytest.raises(TypeError, match="options must be a mapping"):
        _validate_options(
            PostgreSQLOptions(
                dsn="postgresql://localhost/testdb",
                options="invalid",
            )
        )
