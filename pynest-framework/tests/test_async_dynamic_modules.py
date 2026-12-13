
import pytest
from dataclasses import dataclass

from pynest.core.container import Container
from pynest.core.module_registry import ModuleRegistry
from pynest.decorators.module import (
    DynamicModule,
    Module,
    Provider,
)


OPTIONS_TOKEN = "ASYNC_DATABASE_OPTIONS"


@dataclass
class DatabaseOptions:
    url: str
    pool_size: int = 10


class Environment:
    def __init__(self):
        self.database_url = "postgresql://localhost/test"


class Database:
    def __init__(self, options):
        self.options = options
        self.initialized = False
        self.destroyed = False

    async def on_init(self):
        self.initialized = True

    async def on_destroy(self):
        self.destroyed = True


@Module(
    providers=(Environment,),
    exports=(Environment,),
)
class ConfigModule:
    pass


@Module()
class DatabaseModule:

    @classmethod
    def for_root_async(
        cls,
        *,
        use_factory,
        inject=(),
        imports=(),
    ):
        return DynamicModule(
            module=cls,
            imports=tuple(imports),
            providers=(
                Provider(
                    provide=OPTIONS_TOKEN,
                    use_factory=use_factory,
                    inject=tuple(inject),
                ),
                Provider(
                    provide=Database,
                    use_factory=create_database,
                    inject=(OPTIONS_TOKEN,),
                ),
            ),
            exports=(Database,),
        )


async def create_database(options):
    return Database(options)


async def create_options(environment):
    return DatabaseOptions(
        url=environment.database_url,
        pool_size=20,
    )


def create_registry(dynamic_module):
    container = Container()
    registry = ModuleRegistry(container)

    modules = registry.register(dynamic_module)

    return container, registry, modules[-1]


@pytest.mark.asyncio
async def test_async_dynamic_module_resolves_async_configuration():
    dynamic_module = DatabaseModule.for_root_async(
        use_factory=create_options,
        inject=(Environment,),
        imports=(ConfigModule,),
    )

    container, registry, root_module = create_registry(
        dynamic_module
    )

    database = await registry.resolve_async(
        root_module,
        Database,
    )

    assert isinstance(database, Database)
    assert database.options.url == "postgresql://localhost/test"
    assert database.options.pool_size == 20


@pytest.mark.asyncio
async def test_async_configuration_factory_is_awaited():
    calls = []

    async def options_factory(environment):
        calls.append("options")

        return DatabaseOptions(
            url=environment.database_url,
            pool_size=30,
        )

    dynamic_module = DatabaseModule.for_root_async(
        use_factory=options_factory,
        inject=(Environment,),
        imports=(ConfigModule,),
    )

    container, registry, root_module = create_registry(
        dynamic_module
    )

    database = await registry.resolve_async(
        root_module,
        Database,
    )

    assert calls == ["options"]
    assert database.options.pool_size == 30


@pytest.mark.asyncio
async def test_async_factory_dependency_order():
    calls = []

    async def options_factory(environment):
        calls.append("options_factory")

        return DatabaseOptions(
            url=environment.database_url,
        )

    async def database_factory(options):
        calls.append("database_factory")

        return Database(options)

    @Module()
    class OrderedDatabaseModule:
        @classmethod
        def for_root_async(cls):
            return DynamicModule(
                module=cls,
                imports=(ConfigModule,),
                providers=(
                    Provider(
                        provide=OPTIONS_TOKEN,
                        use_factory=options_factory,
                        inject=(Environment,),
                    ),
                    Provider(
                        provide=Database,
                        use_factory=database_factory,
                        inject=(OPTIONS_TOKEN,),
                    ),
                ),
                exports=(Database,),
            )

    dynamic_module = OrderedDatabaseModule.for_root_async()

    container, registry, root_module = create_registry(
        dynamic_module
    )

    await registry.resolve_async(root_module, Database)

    assert calls == [
        "options_factory",
        "database_factory",
    ]


@pytest.mark.asyncio
async def test_async_dynamic_module_singleton_is_cached():
    calls = []

    async def options_factory(environment):
        calls.append("options")

        return DatabaseOptions(
            url=environment.database_url,
        )

    dynamic_module = DatabaseModule.for_root_async(
        use_factory=options_factory,
        inject=(Environment,),
        imports=(ConfigModule,),
    )

    container, registry, root_module = create_registry(
        dynamic_module
    )

    first = await registry.resolve_async(
        root_module,
        Database,
    )

    second = await registry.resolve_async(
        root_module,
        Database,
    )

    assert first is second
    assert calls == ["options"]


@pytest.mark.asyncio
async def test_async_dynamic_module_lifecycle_hooks():
    dynamic_module = DatabaseModule.for_root_async(
        use_factory=create_options,
        inject=(Environment,),
        imports=(ConfigModule,),
    )

    container, registry, root_module = create_registry(
        dynamic_module
    )

    database = await registry.resolve_async(
        root_module,
        Database,
    )

    assert database.initialized is False

    await container.initialize()

    assert database.initialized is True

    await container.shutdown()

    assert database.destroyed is True


@pytest.mark.asyncio
async def test_async_dynamic_module_exports_provider():
    dynamic_module = DatabaseModule.for_root_async(
        use_factory=create_options,
        inject=(Environment,),
        imports=(ConfigModule,),
    )

    container, registry, root_module = create_registry(
        dynamic_module
    )

    @Module(imports=(dynamic_module,))
    class ApplicationModule:
        pass

    app_modules = registry.register(ApplicationModule)
    app_module = app_modules[-1]

    database = await registry.resolve_async(
        app_module,
        Database,
    )

    assert isinstance(database, Database)


@pytest.mark.asyncio
async def test_async_dynamic_module_supports_sync_factory():
    def sync_options_factory(environment):
        return DatabaseOptions(
            url=environment.database_url,
            pool_size=5,
        )

    dynamic_module = DatabaseModule.for_root_async(
        use_factory=sync_options_factory,
        inject=(Environment,),
        imports=(ConfigModule,),
    )

    container, registry, root_module = create_registry(
        dynamic_module
    )

    database = await registry.resolve_async(
        root_module,
        Database,
    )

    assert database.options.pool_size == 5


def test_dynamic_module_still_supports_existing_sync_registration():
    @Module()
    class ExistingModule:
        pass

    dynamic_module = DynamicModule(
        module=ExistingModule,
    )

    container = Container()
    registry = ModuleRegistry(container)

    modules = registry.register(dynamic_module)

    assert modules
    assert modules[-1].__name__ == "ExistingModuleDynamic"
