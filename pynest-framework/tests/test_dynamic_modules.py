
import pytest

from pynest.core.container import Container
from pynest.core.module_registry import ModuleRegistry
from pynest.core.exceptions import (
    ModuleDefinitionException,
    ModuleVisibilityException,
)
from pynest.decorators.module import (
    Module,
    Provider,
    DynamicModule,
)


# =====================================================
# Test classes
# =====================================================

class Database:
    def __init__(self, url, pool_size=5):
        self.url = url
        self.pool_size = pool_size


class DatabaseService:
    def __init__(self, database: Database):
        self.database = database


class Logger:
    pass


class Cache:
    def __init__(self, ttl):
        self.ttl = ttl


# =====================================================
# Helpers
# =====================================================

def create_registry(root_module):
    registry = ModuleRegistry(Container())
    registry.register(root_module)
    return registry


# =====================================================
# Dynamic module factory
# =====================================================

@Module()
class DatabaseModule:

    @classmethod
    def for_root(cls, database_url, pool_size=5):
        database = Database(
            database_url,
            pool_size,
        )

        return DynamicModule(
            module=cls,
            providers=[
                Provider(
                    provide=Database,
                    use_value=database,
                )
            ],
            exports=[Database],
        )


# =====================================================
# Basic dynamic module tests
# =====================================================

def test_dynamic_module_can_be_imported():
    @Module(
        imports=[
            DatabaseModule.for_root(
                "postgresql://localhost/test"
            )
        ]
    )
    class AppModule:
        pass

    registry = create_registry(AppModule)

    database = registry.resolve(
        AppModule,
        Database,
    )

    assert isinstance(database, Database)
    assert database.url == "postgresql://localhost/test"


def test_dynamic_module_receives_configuration():
    @Module(
        imports=[
            DatabaseModule.for_root(
                "postgresql://localhost/test",
                pool_size=20,
            )
        ]
    )
    class AppModule:
        pass

    registry = create_registry(AppModule)

    database = registry.resolve(
        AppModule,
        Database,
    )

    assert database.pool_size == 20


def test_dynamic_module_provider_can_be_injected():
    @Module(
        providers=[DatabaseService],
        imports=[
            DatabaseModule.for_root(
                "postgresql://localhost/test"
            )
        ],
    )
    class AppModule:
        pass

    registry = create_registry(AppModule)

    service = registry.resolve(
        AppModule,
        DatabaseService,
    )

    assert isinstance(service, DatabaseService)
    assert isinstance(service.database, Database)


def test_dynamic_module_exports_are_respected():
    @Module(
        imports=[
            DynamicModule(
                module=DatabaseModule,
                providers=[
                    Provider(
                        provide=Database,
                        use_value=Database("test://database"),
                    )
                ],
            )
        ]
    )
    class AppModule:
        pass

    registry = create_registry(AppModule)

    with pytest.raises(ModuleVisibilityException):
        registry.resolve(AppModule, Database)


# =====================================================
# Static and dynamic provider merging
# =====================================================

@Module(
    providers=[Logger],
    exports=[Logger],
)
class LoggingModule:
    pass


@Module()
class ConfigurableModule:

    @classmethod
    def register(cls, ttl):
        return DynamicModule(
            module=cls,
            providers=[
                Provider(
                    provide=Cache,
                    use_value=Cache(ttl),
                )
            ],
            exports=[Cache],
        )


def test_dynamic_module_preserves_static_providers():
    @Module(
        imports=[
            LoggingModule,
            ConfigurableModule.register(60),
        ]
    )
    class AppModule:
        pass

    registry = create_registry(AppModule)

    logger = registry.resolve(
        AppModule,
        Logger,
    )

    cache = registry.resolve(
        AppModule,
        Cache,
    )

    assert isinstance(logger, Logger)
    assert isinstance(cache, Cache)
    assert cache.ttl == 60


def test_dynamic_module_preserves_static_exports():
    @Module(
        providers=[Logger],
        exports=[Logger],
    )
    class ConfigurableLoggingModule:

        @classmethod
        def register(cls, ttl):
            return DynamicModule(
                module=cls,
                providers=[
                    Provider(
                        provide=Cache,
                        use_value=Cache(ttl),
                    )
                ],
                exports=[Cache],
            )

    @Module(
        imports=[
            ConfigurableLoggingModule.register(120)
        ]
    )
    class AppModule:
        pass

    registry = create_registry(AppModule)

    logger = registry.resolve(
        AppModule,
        Logger,
    )

    cache = registry.resolve(
        AppModule,
        Cache,
    )

    assert isinstance(logger, Logger)
    assert isinstance(cache, Cache)
    assert cache.ttl == 120


# =====================================================
# Nested dynamic module tests
# =====================================================

@Module()
class CacheModule:

    @classmethod
    def register(cls, ttl):
        return DynamicModule(
            module=cls,
            providers=[
                Provider(
                    provide=Cache,
                    use_value=Cache(ttl),
                )
            ],
            exports=[Cache],
        )


@Module()
class InfrastructureModule:

    @classmethod
    def register(cls, database_url, cache_ttl):
        return DynamicModule(
            module=cls,
            imports=[
                DatabaseModule.for_root(database_url),
                CacheModule.register(cache_ttl),
            ],
            exports=[Database, Cache],
        )


def test_nested_dynamic_modules():
    @Module(
        imports=[
            InfrastructureModule.register(
                "postgresql://localhost/app",
                300,
            )
        ]
    )
    class AppModule:
        pass

    registry = create_registry(AppModule)

    database = registry.resolve(
        AppModule,
        Database,
    )

    cache = registry.resolve(
        AppModule,
        Cache,
    )

    assert database.url == "postgresql://localhost/app"
    assert cache.ttl == 300


def test_nested_dynamic_module_provider_injection():
    @Module(
        providers=[DatabaseService],
        imports=[
            InfrastructureModule.register(
                "postgresql://localhost/app",
                300,
            )
        ],
    )
    class AppModule:
        pass

    registry = create_registry(AppModule)

    service = registry.resolve(
        AppModule,
        DatabaseService,
    )

    assert isinstance(service.database, Database)
    assert service.database.url == "postgresql://localhost/app"


# =====================================================
# Dynamic module visibility
# =====================================================

def test_dynamic_module_private_provider_is_not_visible():
    @Module()
    class PrivateModule:

        @classmethod
        def register(cls):
            return DynamicModule(
                module=cls,
                providers=[
                    Provider(
                        provide=Database,
                        use_value=Database("private://database"),
                    )
                ],
            )

    @Module(imports=[PrivateModule.register()])
    class AppModule:
        pass

    registry = create_registry(AppModule)

    with pytest.raises(ModuleVisibilityException):
        registry.resolve(AppModule, Database)


def test_dynamic_module_exported_provider_is_visible():
    @Module()
    class PublicModule:

        @classmethod
        def register(cls):
            return DynamicModule(
                module=cls,
                providers=[
                    Provider(
                        provide=Database,
                        use_value=Database("public://database"),
                    )
                ],
                exports=[Database],
            )

    @Module(imports=[PublicModule.register()])
    class AppModule:
        pass

    registry = create_registry(AppModule)

    database = registry.resolve(
        AppModule,
        Database,
    )

    assert database.url == "public://database"


# =====================================================
# Dynamic module validation
# =====================================================

def test_dynamic_module_requires_module_class():
    @Module()
    class InvalidModule:
        pass

    invalid_dynamic_module = DynamicModule(
        module="not-a-module",
    )

    @Module(imports=[invalid_dynamic_module])
    class AppModule:
        pass

    with pytest.raises(ModuleDefinitionException):
        create_registry(AppModule)


def test_dynamic_module_requires_decorated_module():
    class UndecoratedModule:
        pass

    invalid_dynamic_module = DynamicModule(
        module=UndecoratedModule,
    )

    @Module(imports=[invalid_dynamic_module])
    class AppModule:
        pass

    with pytest.raises(ModuleDefinitionException):
        create_registry(AppModule)


def test_dynamic_module_rejects_invalid_import():
    @Module(imports=["invalid-module"])
    class AppModule:
        pass

    with pytest.raises(ModuleDefinitionException):
        create_registry(AppModule)


# =====================================================
# Static module backward compatibility
# =====================================================

def test_existing_static_modules_still_work():
    @Module(
        providers=[Logger],
        exports=[Logger],
    )
    class LoggerModule:
        pass

    @Module(imports=[LoggerModule])
    class AppModule:
        pass

    registry = create_registry(AppModule)

    logger = registry.resolve(
        AppModule,
        Logger,
    )

    assert isinstance(logger, Logger)


def test_dynamic_module_does_not_modify_original_module():
    original_metadata = DatabaseModule.__pynest_module__

    dynamic = DatabaseModule.for_root(
        "postgresql://localhost/test"
    )

    @Module(imports=[dynamic])
    class AppModule:
        pass

    registry = create_registry(AppModule)

    assert isinstance(
        registry.resolve(AppModule, Database),
        Database,
    )

    assert DatabaseModule.__pynest_module__ is original_metadata
