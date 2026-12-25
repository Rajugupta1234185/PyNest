import pytest

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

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


def test_sync_engine_is_registered_and_injected():
    module = SQLAlchemyModule.for_root(
        url="sqlite:///:memory:",
    )

    registry = create_registry(module)

    engine = registry.resolve(
        module,
        get_connection_token(),
    )

    assert isinstance(engine, Engine)


def test_sync_session_factory_is_registered():
    module = SQLAlchemyModule.for_root(
        url="sqlite:///:memory:",
    )

    registry = create_registry(module)

    factory = registry.resolve(
        module,
        get_sqlalchemy_session_factory_token(),
    )

    assert isinstance(factory, sessionmaker)


def test_sync_session_factory_can_execute_queries():
    module = SQLAlchemyModule.for_root(
        url="sqlite:///:memory:",
    )

    registry = create_registry(module)

    factory = registry.resolve(
        module,
        get_sqlalchemy_session_factory_token(),
    )

    with factory() as session:
        result = session.execute(text("SELECT 42")).scalar_one()

    assert result == 42


def test_sync_engine_options_are_applied():
    module = SQLAlchemyModule.for_root(
        url="sqlite:///:memory:",
        engine_options={
            "echo": True,
        },
    )

    registry = create_registry(module)

    engine = registry.resolve(
        module,
        get_connection_token(),
    )

    assert engine.echo is True


def test_named_connection_tokens_are_supported():
    module = SQLAlchemyModule.for_root(
        name="analytics",
        url="sqlite:///:memory:",
    )

    registry = create_registry(module)

    engine = registry.resolve(
        module,
        get_connection_token("analytics"),
    )

    factory = registry.resolve(
        module,
        get_sqlalchemy_session_factory_token("analytics"),
    )

    assert isinstance(engine, Engine)
    assert isinstance(factory, sessionmaker)


def test_session_factory_uses_configured_options():
    module = SQLAlchemyModule.for_root(
        url="sqlite:///:memory:",
        session_options={
            "expire_on_commit": False,
            "autoflush": False,
        },
    )

    registry = create_registry(module)

    factory = registry.resolve(
        module,
        get_sqlalchemy_session_factory_token(),
    )

    assert factory.kw["expire_on_commit"] is False
    assert factory.kw["autoflush"] is False


def test_database_service_owns_engine_lifecycle():
    import asyncio

    module = SQLAlchemyModule.for_root(
        url="sqlite:///:memory:",
    )

    registry = create_registry(module)

    database_module = module.imports[-1]

    engine = registry.resolve(
        module,
        get_connection_token(),
    )

    service = registry.resolve(
        database_module,
        get_database_service_token(),
    )

    assert service.client is engine

    asyncio.run(service.on_destroy())

    assert service._closed is True


def test_invalid_empty_url_is_rejected():
    module = SQLAlchemyModule.for_root(
        url="",
    )

    registry = create_registry(module)

    with pytest.raises(ValueError, match="database URL"):
        registry.resolve(
            module,
            get_connection_token(),
        )


def test_invalid_connection_name_is_rejected():
    with pytest.raises(ValueError, match="connection name"):
        SQLAlchemyModule.for_root(
            name=" ",
            url="sqlite:///:memory:",
        )


def test_url_and_factory_cannot_both_be_provided():
    with pytest.raises(ValueError, match="either url or use_factory"):
        from pynest.integrations.sqlalchemy.sqlalchemy_options import (
            SQLAlchemyOptions,
        )
        from pynest.integrations.sqlalchemy.sqlalchemy_module import (
            _validate_options,
        )

        _validate_options(
            SQLAlchemyOptions(
                url="sqlite:///:memory:",
                use_factory=lambda: "sqlite:///:memory:",
            )
        )


def test_factory_can_create_engine():
    module = SQLAlchemyModule.for_root_async(
        use_factory=lambda: "sqlite:///:memory:",
    )

    registry = create_registry(module)

    engine = registry.resolve(
        module,
        get_connection_token(),
    )

    assert isinstance(engine, Engine)


@pytest.mark.asyncio
async def test_async_factory_can_provide_database_url():
    async def get_url():
        return "sqlite:///:memory:"

    module = SQLAlchemyModule.for_root_async(
        use_factory=get_url,
    )

    registry = create_registry(module)

    engine = await registry.resolve_async(
        module,
        get_connection_token(),
    )

    assert isinstance(engine, Engine)


def test_global_module_option_is_preserved():
    module = SQLAlchemyModule.for_root(
        url="sqlite:///:memory:",
        is_global=True,
    )

    registry = create_registry(module)

    assert any(
        getattr(registered, "__pynest_global__", False)
        for registered in registry.modules
    )


def test_session_factory_token_is_unique_per_connection():
    default_token = get_sqlalchemy_session_factory_token()
    analytics_token = get_sqlalchemy_session_factory_token(
        "analytics"
    )

    assert default_token != analytics_token


def test_feature_modules_share_reexported_sqlalchemy_session_factory():
    from pynest import Module, Provider

    session_token = get_sqlalchemy_session_factory_token()
    sqlalchemy_module = SQLAlchemyModule.for_root(
        url="sqlite:///:memory:",
        engine_options={"connect_args": {"check_same_thread": False}},
    )

    @Module(imports=(sqlalchemy_module,), exports=(session_token,))
    class DatabaseModule:
        pass

    class FirstRepository:
        def __init__(self, sessions):
            self.sessions = sessions

    class SecondRepository:
        def __init__(self, sessions):
            self.sessions = sessions

    @Module(
        imports=(DatabaseModule,),
        providers=(Provider(
            provide=FirstRepository,
            use_factory=lambda sessions: FirstRepository(sessions),
            inject=(session_token,),
        ),),
        exports=(FirstRepository,),
    )
    class FirstFeature:
        pass

    @Module(
        imports=(DatabaseModule,),
        providers=(Provider(
            provide=SecondRepository,
            use_factory=lambda sessions: SecondRepository(sessions),
            inject=(session_token,),
        ),),
        exports=(SecondRepository,),
    )
    class SecondFeature:
        pass

    @Module(imports=(FirstFeature, SecondFeature))
    class AppModule:
        pass

    registry = create_registry(AppModule)
    first = registry.resolve(FirstFeature, FirstRepository)
    second = registry.resolve(SecondFeature, SecondRepository)
    first_factory = first.sessions
    second_factory = second.sessions

    assert first_factory is second_factory
    assert len([
        module for module in registry.modules
        if getattr(module, "__pynest_dynamic_module__", False)
        and module.__name__.startswith("SQLAlchemyModule")
    ]) == 1

    with first_factory() as first_session, second_factory() as second_session:
        assert first_session is not second_session
        assert first_session.get_bind() is second_session.get_bind()
        assert first_session.execute(text("SELECT 1")).scalar_one() == 1
        assert second_session.execute(text("SELECT 2")).scalar_one() == 2
