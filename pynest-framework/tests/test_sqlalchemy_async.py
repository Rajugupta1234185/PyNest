
import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
)

from pynest.core.container import Container
from pynest.core.module_registry import ModuleRegistry
from pynest.database import (
    get_connection_token,
    get_database_service_token,
)
from pynest.integrations.sqlalchemy import (
    SQLAlchemyModule,
    get_sqlalchemy_session_factory_token,
)


def create_registry(module):
    registry = ModuleRegistry(Container())
    registry.register(module)
    return registry


@pytest.mark.asyncio
async def test_async_engine_is_registered_and_injected():
    module = SQLAlchemyModule.for_root(
        url="sqlite+aiosqlite:///:memory:",
        is_async=True,
    )
    registry = create_registry(module)

    engine = await registry.resolve_async(
        module,
        get_connection_token(),
    )

    assert isinstance(engine, AsyncEngine)

    await engine.dispose()


@pytest.mark.asyncio
async def test_async_session_factory_is_registered():
    module = SQLAlchemyModule.for_root(
        url="sqlite+aiosqlite:///:memory:",
        is_async=True,
    )
    registry = create_registry(module)

    factory = await registry.resolve_async(
        module,
        get_sqlalchemy_session_factory_token(),
    )

    assert isinstance(factory, async_sessionmaker)

    engine = await registry.resolve_async(
        module,
        get_connection_token(),
    )
    await engine.dispose()


@pytest.mark.asyncio
async def test_async_session_can_execute_queries():
    module = SQLAlchemyModule.for_root(
        url="sqlite+aiosqlite:///:memory:",
        is_async=True,
    )
    registry = create_registry(module)

    factory = await registry.resolve_async(
        module,
        get_sqlalchemy_session_factory_token(),
    )

    async with factory() as session:
        assert isinstance(session, AsyncSession)

        result = await session.execute(text("SELECT 42"))
        assert result.scalar_one() == 42

    service_module = module.imports[0]
    service = await registry.resolve_async(
        service_module,
        get_database_service_token(),
    )
    await service.on_destroy()


@pytest.mark.asyncio
async def test_async_session_factory_options_are_applied():
    module = SQLAlchemyModule.for_root(
        url="sqlite+aiosqlite:///:memory:",
        is_async=True,
        session_options={
            "expire_on_commit": False,
            "autoflush": False,
        },
    )
    registry = create_registry(module)

    factory = await registry.resolve_async(
        module,
        get_sqlalchemy_session_factory_token(),
    )

    assert factory.kw["expire_on_commit"] is False
    assert factory.kw["autoflush"] is False

    service_module = module.imports[0]
    service = await registry.resolve_async(
        service_module,
        get_database_service_token(),
    )
    await service.on_destroy()


@pytest.mark.asyncio
async def test_async_database_service_disposes_engine():
    module = SQLAlchemyModule.for_root(
        url="sqlite+aiosqlite:///:memory:",
        is_async=True,
    )
    registry = create_registry(module)

    engine = await registry.resolve_async(
        module,
        get_connection_token(),
    )

    service_module = module.imports[0]
    service = await registry.resolve_async(
        service_module,
        get_database_service_token(),
    )

    assert service.client is engine
    assert service._closed is False

    await service.on_destroy()

    assert service._closed is True


@pytest.mark.asyncio
async def test_concurrent_async_sessions_are_independent():
    module = SQLAlchemyModule.for_root(
        url="sqlite+aiosqlite:///:memory:",
        is_async=True,
    )
    registry = create_registry(module)

    factory = await registry.resolve_async(
        module,
        get_sqlalchemy_session_factory_token(),
    )

    async with factory() as session_one:
        async with factory() as session_two:
            assert session_one is not session_two

            async def execute_query(session, value):
                result = await session.execute(
                    text("SELECT :value"),
                    {"value": value},
                )
                return result.scalar_one()

            results = await asyncio.gather(
                execute_query(session_one, 100),
                execute_query(session_two, 200),
            )

            assert results == [100, 200]

    service_module = module.imports[0]
    service = await registry.resolve_async(
        service_module,
        get_database_service_token(),
    )
    await service.on_destroy()
