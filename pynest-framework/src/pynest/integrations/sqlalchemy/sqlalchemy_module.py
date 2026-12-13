import inspect
from collections.abc import Mapping
from typing import Any, Callable

from pynest.decorators.module import DynamicModule, Module, Provider
from pynest.database import DatabaseModule, get_connection_token

from pynest.integrations.sqlalchemy.sqlalchemy_options import (
    SQLAlchemyOptions,
)
from pynest.integrations.sqlalchemy.sqlalchemy_tokens import (
    get_sqlalchemy_session_factory_token,
)


def _load_sqlalchemy():
    """Load synchronous SQLAlchemy components only."""
    try:
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        return create_engine, sessionmaker

    except ImportError as exc:
        raise ImportError(
            "The SQLAlchemy integration requires SQLAlchemy 2.x. "
            'Install it with: pip install "pynest-framework[sqlalchemy]"'
        ) from exc


def _load_sqlalchemy_async():
    """Load asynchronous SQLAlchemy components only."""
    try:
        from sqlalchemy.ext.asyncio import (
            async_sessionmaker,
            create_async_engine,
        )

        return create_async_engine, async_sessionmaker

    except ImportError as exc:
        raise ImportError(
            "Async SQLAlchemy requires SQLAlchemy 2.x with asyncio support. "
            'Install it with: pip install "pynest-framework[sqlalchemy]"'
        ) from exc


def _validate_options(options: SQLAlchemyOptions):
    if not isinstance(options.name, str) or not options.name.strip():
        raise ValueError(
            "SQLAlchemy connection name must be a non-empty string."
        )

    if not isinstance(options.is_async, bool):
        raise TypeError("is_async must be a boolean.")

    if not isinstance(options.is_global, bool):
        raise TypeError("is_global must be a boolean.")

    if options.url is not None and not isinstance(options.url, str):
        raise TypeError("url must be a string.")

    if options.use_factory is not None and not callable(
        options.use_factory
    ):
        raise TypeError("use_factory must be callable.")

    if options.url is not None and options.use_factory is not None:
        raise ValueError(
            "Specify either url or use_factory, not both."
        )

    if options.url is None and options.use_factory is None:
        raise ValueError(
            "SQLAlchemyModule requires url or use_factory."
        )

    if not isinstance(options.inject, tuple):
        raise TypeError("inject must be a tuple.")

    if options.use_factory is None and options.inject:
        raise ValueError(
            "inject can only be used with use_factory."
        )

    if not isinstance(options.engine_options, Mapping):
        raise TypeError("engine_options must be a mapping.")

    if not isinstance(options.session_options, Mapping):
        raise TypeError("session_options must be a mapping.")


def _create_engine(url: str, options: SQLAlchemyOptions):
    if not isinstance(url, str) or not url.strip():
        raise ValueError(
            "The SQLAlchemy database URL must be a non-empty string."
        )

    engine_options = dict(options.engine_options)

    if options.is_async:
        create_async_engine, _ = _load_sqlalchemy_async()
        return create_async_engine(url, **engine_options)

    create_engine, _ = _load_sqlalchemy()
    return create_engine(url, **engine_options)

def _create_engine_factory(options: SQLAlchemyOptions):
    if options.url is not None:

        def create():
            return _create_engine(options.url, options)

        return create

    factory = options.use_factory

    if inspect.iscoroutinefunction(factory):

        async def create(*dependencies):
            url = await factory(*dependencies)
            return _create_engine(url, options)

        return create

    def create(*dependencies):
        result = factory(*dependencies)

        if inspect.isawaitable(result):

            async def create_async():
                url = await result
                return _create_engine(url, options)

            return create_async()

        return _create_engine(result, options)

    return create


def _create_session_factory(options: SQLAlchemyOptions):
    session_options = dict(options.session_options)

    if options.is_async:
        _, async_sessionmaker = _load_sqlalchemy_async()

        if "class_" in session_options:
            raise ValueError(
                "class_ cannot be overridden for an async session factory."
            )

        def create(engine):
            return async_sessionmaker(
                bind=engine,
                **session_options,
            )

        return create

    _, sessionmaker = _load_sqlalchemy()

    if "class_" in session_options:
        raise ValueError(
            "class_ cannot be overridden for a synchronous session factory."
        )

    def create(engine):
        return sessionmaker(
            bind=engine,
            **session_options,
        )

    return create

    def create(engine):
        return sessionmaker(
            bind=engine,
            **session_options,
        )

    return create


def _build_dynamic_module(options: SQLAlchemyOptions, imports=()):
    _validate_options(options)

    connection_token = get_connection_token(options.name)
    session_factory_token = (
        get_sqlalchemy_session_factory_token(options.name)
    )

    engine_factory = _create_engine_factory(options)

    database_module = DatabaseModule.for_root_async(
        name=options.name,
        use_factory=engine_factory,
        inject=options.inject,
        disconnect=lambda engine: engine.dispose(),
        is_global=False,
    )

    session_factory_provider = Provider(
        provide=session_factory_token,
        use_factory=_create_session_factory(options),
        inject=(connection_token,),
        scope="singleton",
    )

    return DynamicModule(
        module=SQLAlchemyModule,
        imports=(
            *tuple(imports),
            database_module,
        ),
        providers=(session_factory_provider,),
        exports=(
            connection_token,
            session_factory_token,
        ),
        global_module=options.is_global,
    )


@Module()
class SQLAlchemyModule:

    @classmethod
    def for_root(
        cls,
        *,
        url: str,
        name: str = "default",
        is_async: bool = False,
        engine_options: dict[str, Any] | None = None,
        session_options: dict[str, Any] | None = None,
        is_global: bool = False,
    ):
        options = SQLAlchemyOptions(
            name=name,
            url=url,
            is_async=is_async,
            engine_options=dict(engine_options or {}),
            session_options=dict(session_options or {}),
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
        is_async: bool = False,
        engine_options: dict[str, Any] | None = None,
        session_options: dict[str, Any] | None = None,
        is_global: bool = False,
    ):
        options = SQLAlchemyOptions(
            name=name,
            use_factory=use_factory,
            inject=tuple(inject),
            is_async=is_async,
            engine_options=dict(engine_options or {}),
            session_options=dict(session_options or {}),
            is_global=is_global,
        )

        return _build_dynamic_module(
            options,
            imports=imports,
        )