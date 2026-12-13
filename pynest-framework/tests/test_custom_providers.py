
import pytest

from pynest.core.container import Container
from pynest.core.module_registry import ModuleRegistry
from pynest.core.exceptions import (
    ModuleDefinitionException,
    ModuleVisibilityException,
)
from pynest.decorators.module import Module, Provider


# =====================================================
# Test interfaces and implementations
# =====================================================

class Storage:
    def save(self, value):
        raise NotImplementedError


class LocalStorage(Storage):

    def __init__(self):
        self.data = []

    def save(self, value):
        self.data.append(value)


class CloudStorage(Storage):

    def __init__(self):
        self.data = []

    def save(self, value):
        self.data.append(value)


class Database:

    def __init__(self):
        self.connected = True


class UserService:

    def __init__(self, database: Database):
        self.database = database


class Config:
    pass


class Logger:

    def __init__(self, config: Config):
        self.config = config


# =====================================================
# Helpers
# =====================================================

def create_registry(root_module):
    registry = ModuleRegistry(Container())
    registry.register(root_module)
    return registry


# =====================================================
# Class provider tests
# =====================================================

def test_use_class_provider():
    @Module(
        providers=[
            Provider(
                provide=Storage,
                use_class=LocalStorage,
            )
        ],
        exports=[Storage],
    )
    class StorageModule:
        pass

    @Module(imports=[StorageModule])
    class AppModule:
        pass

    registry = create_registry(AppModule)

    storage = registry.resolve(AppModule, Storage)

    assert isinstance(storage, LocalStorage)


def test_use_class_provider_injects_dependencies():
    @Module(
        providers=[
            Database,
            Provider(
                provide=UserService,
                use_class=UserService,
            ),
        ],
        exports=[UserService],
    )
    class UserModule:
        pass

    @Module(imports=[UserModule])
    class AppModule:
        pass

    registry = create_registry(AppModule)

    service = registry.resolve(AppModule, UserService)

    assert isinstance(service, UserService)
    assert isinstance(service.database, Database)
    assert service.database.connected is True


def test_use_class_provider_singleton_scope():
    @Module(
        providers=[
            Provider(
                provide=Storage,
                use_class=LocalStorage,
            )
        ],
    )
    class StorageModule:
        pass

    registry = create_registry(StorageModule)

    first = registry.resolve(StorageModule, Storage)
    second = registry.resolve(StorageModule, Storage)

    assert first is second


# =====================================================
# Factory provider tests
# =====================================================

def test_use_factory_provider():
    def create_storage():
        return LocalStorage()

    @Module(
        providers=[
            Provider(
                provide=Storage,
                use_factory=create_storage,
            )
        ],
    )
    class StorageModule:
        pass

    registry = create_registry(StorageModule)

    storage = registry.resolve(StorageModule, Storage)

    assert isinstance(storage, LocalStorage)


def test_use_factory_provider_with_dependencies():
    def create_user_service(database):
        return UserService(database)

    @Module(
        providers=[
            Database,
            Provider(
                provide=UserService,
                use_factory=create_user_service,
                inject=[Database],
            ),
        ],
    )
    class UserModule:
        pass

    registry = create_registry(UserModule)

    service = registry.resolve(UserModule, UserService)

    assert isinstance(service, UserService)
    assert isinstance(service.database, Database)


@pytest.mark.asyncio
async def test_use_async_factory_provider():
    async def create_storage():
        return LocalStorage()

    @Module(
        providers=[
            Provider(
                provide=Storage,
                use_factory=create_storage,
            )
        ],
    )
    class StorageModule:
        pass

    registry = create_registry(StorageModule)

    storage = await registry.resolve_async(
        StorageModule,
        Storage,
    )

    assert isinstance(storage, LocalStorage)


@pytest.mark.asyncio
async def test_use_async_factory_with_dependencies():
    async def create_user_service(database):
        return UserService(database)

    @Module(
        providers=[
            Database,
            Provider(
                provide=UserService,
                use_factory=create_user_service,
                inject=[Database],
            ),
        ],
    )
    class UserModule:
        pass

    registry = create_registry(UserModule)

    service = await registry.resolve_async(
        UserModule,
        UserService,
    )

    assert isinstance(service, UserService)
    assert isinstance(service.database, Database)


# =====================================================
# Value provider tests
# =====================================================

def test_use_value_provider():
    config = {
        "debug": True,
        "port": 8000,
    }

    @Module(
        providers=[
            Provider(
                provide=Config,
                use_value=config,
            )
        ],
    )
    class ConfigModule:
        pass

    registry = create_registry(ConfigModule)

    result = registry.resolve(ConfigModule, Config)

    assert result is config
    assert result["debug"] is True
    assert result["port"] == 8000


def test_use_value_provider_preserves_identity():
    config = object()

    @Module(
        providers=[
            Provider(
                provide=Config,
                use_value=config,
            )
        ],
    )
    class ConfigModule:
        pass

    registry = create_registry(ConfigModule)

    first = registry.resolve(ConfigModule, Config)
    second = registry.resolve(ConfigModule, Config)

    assert first is config
    assert second is config
    assert first is second


def test_use_value_provider_supports_none():
    @Module(
        providers=[
            Provider(
                provide=Config,
                use_value=None,
            )
        ],
    )
    class ConfigModule:
        pass

    registry = create_registry(ConfigModule)

    assert registry.resolve(ConfigModule, Config) is None


# =====================================================
# Existing provider alias tests
# =====================================================

def test_use_existing_provider():
    @Module(
        providers=[
            LocalStorage,
            Provider(
                provide=Storage,
                use_existing=LocalStorage,
            ),
        ],
    )
    class StorageModule:
        pass

    registry = create_registry(StorageModule)

    storage = registry.resolve(StorageModule, Storage)

    assert isinstance(storage, LocalStorage)


def test_use_existing_preserves_singleton_identity():
    @Module(
        providers=[
            LocalStorage,
            Provider(
                provide=Storage,
                use_existing=LocalStorage,
            ),
        ],
    )
    class StorageModule:
        pass

    registry = create_registry(StorageModule)

    original = registry.resolve(
        StorageModule,
        LocalStorage,
    )

    alias = registry.resolve(
        StorageModule,
        Storage,
    )

    assert original is alias


def test_multiple_aliases_resolve_same_instance():
    @Module(
        providers=[
            LocalStorage,
            Provider(
                provide="PRIMARY_STORAGE",
                use_existing=LocalStorage,
            ),
            Provider(
                provide="BACKUP_REFERENCE",
                use_existing=LocalStorage,
            ),
        ],
    )
    class StorageModule:
        pass

    registry = create_registry(StorageModule)

    original = registry.resolve(
        StorageModule,
        LocalStorage,
    )

    primary = registry.resolve(
        StorageModule,
        "PRIMARY_STORAGE",
    )

    backup = registry.resolve(
        StorageModule,
        "BACKUP_REFERENCE",
    )

    assert original is primary
    assert original is backup


# =====================================================
# Provider scope tests
# =====================================================

def test_transient_class_provider():
    @Module(
        providers=[
            Provider(
                provide=Storage,
                use_class=LocalStorage,
                scope="transient",
            )
        ],
    )
    class StorageModule:
        pass

    registry = create_registry(StorageModule)

    first = registry.resolve(StorageModule, Storage)
    second = registry.resolve(StorageModule, Storage)

    assert isinstance(first, LocalStorage)
    assert isinstance(second, LocalStorage)
    assert first is not second


def test_singleton_factory_provider():
    calls = []

    def create_storage():
        instance = LocalStorage()
        calls.append(instance)
        return instance

    @Module(
        providers=[
            Provider(
                provide=Storage,
                use_factory=create_storage,
                scope="singleton",
            )
        ],
    )
    class StorageModule:
        pass

    registry = create_registry(StorageModule)

    first = registry.resolve(StorageModule, Storage)
    second = registry.resolve(StorageModule, Storage)

    assert first is second
    assert len(calls) == 1


# =====================================================
# Module visibility tests
# =====================================================

def test_exported_custom_provider_is_visible():
    @Module(
        providers=[
            Provider(
                provide=Storage,
                use_class=LocalStorage,
            )
        ],
        exports=[Storage],
    )
    class StorageModule:
        pass

    @Module(imports=[StorageModule])
    class AppModule:
        pass

    registry = create_registry(AppModule)

    storage = registry.resolve(AppModule, Storage)

    assert isinstance(storage, LocalStorage)


def test_non_exported_custom_provider_is_not_visible():
    @Module(
        providers=[
            Provider(
                provide=Storage,
                use_class=LocalStorage,
            )
        ],
    )
    class StorageModule:
        pass

    @Module(imports=[StorageModule])
    class AppModule:
        pass

    registry = create_registry(AppModule)

    with pytest.raises(ModuleVisibilityException):
        registry.resolve(AppModule, Storage)


def test_provider_is_visible_inside_own_module():
    @Module(
        providers=[
            Provider(
                provide=Storage,
                use_class=LocalStorage,
            )
        ],
    )
    class StorageModule:
        pass

    registry = create_registry(StorageModule)

    assert isinstance(
        registry.resolve(StorageModule, Storage),
        LocalStorage,
    )


def test_dictionary_provider_definition():
    @Module(
        providers=[
            {
                "provide": Storage,
                "use_class": LocalStorage,
            }
        ],
    )
    class StorageModule:
        pass

    registry = create_registry(StorageModule)

    assert isinstance(
        registry.resolve(StorageModule, Storage),
        LocalStorage,
    )


# =====================================================
# Provider validation tests
# =====================================================

@pytest.mark.parametrize(
    "definition",
    [
        {},
        {"provide": Storage},
        {
            "provide": Storage,
            "use_class": LocalStorage,
            "use_value": object(),
        },
        {
            "provide": Storage,
            "use_factory": lambda: LocalStorage(),
            "use_value": object(),
        },
        {
            "provide": Storage,
            "use_class": LocalStorage,
            "unknown_option": True,
        },
    ],
)
def test_invalid_dictionary_provider(definition):
    @Module(providers=[definition])
    class InvalidModule:
        pass

    with pytest.raises(ModuleDefinitionException):
        create_registry(InvalidModule)


def test_invalid_provider_class():
    @Module(
        providers=[
            Provider(
                provide=Storage,
                use_class="not-a-class",
            )
        ],
    )
    class InvalidModule:
        pass

    with pytest.raises(ModuleDefinitionException):
        create_registry(InvalidModule)


def test_invalid_factory_provider():
    @Module(
        providers=[
            Provider(
                provide=Storage,
                use_factory="not-callable",
            )
        ],
    )
    class InvalidModule:
        pass

    with pytest.raises(ModuleDefinitionException):
        create_registry(InvalidModule)


def test_provider_cannot_alias_itself():
    @Module(
        providers=[
            Provider(
                provide=Storage,
                use_existing=Storage,
            )
        ],
    )
    class InvalidModule:
        pass

    with pytest.raises(ModuleDefinitionException):
        create_registry(InvalidModule)


@pytest.mark.parametrize(
    "scope",
    [
        "invalid",
        "global",
        "scoped",
    ],
)
def test_invalid_provider_scope(scope):
    @Module(
        providers=[
            Provider(
                provide=Storage,
                use_class=LocalStorage,
                scope=scope,
            )
        ],
    )
    class InvalidModule:
        pass

    with pytest.raises(ModuleDefinitionException):
        create_registry(InvalidModule)


def test_provider_requires_exactly_one_strategy():
    @Module(
        providers=[
            Provider(
                provide=Storage,
                use_class=LocalStorage,
                use_factory=lambda: LocalStorage(),
            )
        ],
    )
    class InvalidModule:
        pass

    with pytest.raises(ModuleDefinitionException):
        create_registry(InvalidModule)
