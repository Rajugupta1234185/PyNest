
import pytest

from sqlalchemy import Engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import QueuePool

from pynest.core.container import Container
from pynest.core.module_registry import ModuleRegistry
from pynest.database import get_connection_token
from pynest.integrations.sqlalchemy import (
    SQLAlchemyModule,
    get_sqlalchemy_session_factory_token,
)


def create_registry(module):
    registry = ModuleRegistry(Container())
    registry.register(module)
    return registry


def test_connection_pool_options_are_applied(tmp_path):
    database_file = tmp_path / "pool_test.db"

    module = SQLAlchemyModule.for_root(
        url=f"sqlite:///{database_file}",
        engine_options={
            "poolclass": QueuePool,
            "pool_size": 3,
            "max_overflow": 5,
            "pool_pre_ping": True,
        },
    )

    registry = create_registry(module)

    engine = registry.resolve(
        module,
        get_connection_token(),
    )

    assert isinstance(engine, Engine)
    assert engine.pool.size() == 3
    assert engine.pool._max_overflow == 5
    assert engine.pool._pre_ping is True

    engine.dispose()


def test_multiple_named_connections_are_independent(tmp_path):
    primary_file = tmp_path / "primary.db"
    analytics_file = tmp_path / "analytics.db"

    primary = SQLAlchemyModule.for_root(
        name="primary",
        url=f"sqlite:///{primary_file}",
    )

    analytics = SQLAlchemyModule.for_root(
        name="analytics",
        url=f"sqlite:///{analytics_file}",
    )

    from pynest.decorators.module import Module

    @Module(imports=(primary, analytics))
    class AppModule:
        pass

    registry = create_registry(AppModule)

    primary_engine = registry.resolve(
        AppModule,
        get_connection_token("primary"),
    )

    analytics_engine = registry.resolve(
        AppModule,
        get_connection_token("analytics"),
    )

    assert isinstance(primary_engine, Engine)
    assert isinstance(analytics_engine, Engine)
    assert primary_engine is not analytics_engine

    assert primary_engine.url.database != analytics_engine.url.database

    primary_engine.dispose()
    analytics_engine.dispose()


def test_named_session_factories_are_independent(tmp_path):
    primary_file = tmp_path / "primary_sessions.db"
    analytics_file = tmp_path / "analytics_sessions.db"

    primary = SQLAlchemyModule.for_root(
        name="primary",
        url=f"sqlite:///{primary_file}",
    )

    analytics = SQLAlchemyModule.for_root(
        name="analytics",
        url=f"sqlite:///{analytics_file}",
    )

    from pynest.decorators.module import Module

    @Module(imports=(primary, analytics))
    class AppModule:
        pass

    registry = create_registry(AppModule)

    primary_factory = registry.resolve(
        AppModule,
        get_sqlalchemy_session_factory_token("primary"),
    )

    analytics_factory = registry.resolve(
        AppModule,
        get_sqlalchemy_session_factory_token("analytics"),
    )

    assert isinstance(primary_factory, sessionmaker)
    assert isinstance(analytics_factory, sessionmaker)
    assert primary_factory is not analytics_factory

    primary_engine = registry.resolve(
        AppModule,
        get_connection_token("primary"),
    )

    analytics_engine = registry.resolve(
        AppModule,
        get_connection_token("analytics"),
    )

    primary_engine.dispose()
    analytics_engine.dispose()


def test_transaction_rollback_works_with_session_factory(tmp_path):
    database_file = tmp_path / "transactions.db"

    module = SQLAlchemyModule.for_root(
        url=f"sqlite:///{database_file}",
    )

    registry = create_registry(module)

    factory = registry.resolve(
        module,
        get_sqlalchemy_session_factory_token(),
    )

    with factory() as session:
        session.execute(
            text("CREATE TABLE accounts (id INTEGER PRIMARY KEY, balance INTEGER)")
        )
        session.commit()

    with pytest.raises(RuntimeError):
        with factory.begin() as session:
            session.execute(
                text("INSERT INTO accounts (id, balance) VALUES (1, 500)")
            )
            raise RuntimeError("Force rollback")

    with factory() as session:
        result = session.execute(
            text("SELECT COUNT(*) FROM accounts")
        ).scalar_one()

    assert result == 0

    engine = registry.resolve(
        module,
        get_connection_token(),
    )
    engine.dispose()


def test_invalid_session_class_override_is_rejected():
    with pytest.raises(ValueError, match="class_"):
        SQLAlchemyModule.for_root(
            url="sqlite:///:memory:",
            session_options={
                "class_": object,
            },
        )


def test_engine_options_are_not_modified():
    engine_options = {
        "echo": True,
    }

    module = SQLAlchemyModule.for_root(
        url="sqlite:///:memory:",
        engine_options=engine_options,
    )

    registry = create_registry(module)

    registry.resolve(
        module,
        get_connection_token(),
    )

    assert engine_options == {
        "echo": True,
    }
