
import pytest

from pynest.config import (
    ConfigModule,
    ConfigService,
    ConfigurationException,
)
from pynest.core.container import Container
from pynest.core.module_registry import ModuleRegistry
from pynest.decorators.module import Module


def test_config_service_get_and_default():
    config = ConfigService({
        "APP_NAME": "PyNest",
    })

    assert config.get("APP_NAME") == "PyNest"
    assert config.get("MISSING", "default") == "default"


def test_config_service_type_conversion():
    config = ConfigService({
        "PORT": "8000",
        "RATE": "2.5",
        "DEBUG": "true",
    })

    assert config.get_int("PORT") == 8000
    assert config.get_float("RATE") == 2.5
    assert config.get_bool("DEBUG") is True


def test_config_service_boolean_values():
    config = ConfigService({
        "A": "yes",
        "B": "no",
        "C": "1",
        "D": "0",
    })

    assert config.get_bool("A") is True
    assert config.get_bool("B") is False
    assert config.get_bool("C") is True
    assert config.get_bool("D") is False


def test_config_service_invalid_boolean():
    config = ConfigService({
        "DEBUG": "sometimes",
    })

    with pytest.raises(ConfigurationException):
        config.get_bool("DEBUG")


def test_config_service_invalid_integer():
    config = ConfigService({
        "PORT": "invalid",
    })

    with pytest.raises(ConfigurationException):
        config.get_int("PORT")


def test_config_service_required_value():
    config = ConfigService({})

    with pytest.raises(ConfigurationException):
        config.get_or_raise("DATABASE_URL")


def test_config_service_nested_values():
    config = ConfigService({
        "database": {
            "host": "localhost",
            "port": 5432,
        }
    })

    assert config.get("database.host") == "localhost"
    assert config.get_int("database.port") == 5432


def test_config_service_has_and_get_all():
    config = ConfigService({
        "APP_NAME": "PyNest",
    })

    assert config.has("APP_NAME") is True
    assert config.has("MISSING") is False
    assert config.get_all()["APP_NAME"] == "PyNest"


def test_load_env_file(tmp_path):
    env_file = tmp_path / ".env"

    env_file.write_text(
        """
# Application configuration
APP_NAME=PyNest
PORT=8000
DEBUG=true
DATABASE_URL="postgresql://localhost/test"
""".strip(),
        encoding="utf-8",
    )

    from pynest.config import load_env_file

    values = load_env_file(env_file)

    assert values["APP_NAME"] == "PyNest"
    assert values["PORT"] == "8000"
    assert values["DEBUG"] == "true"
    assert values["DATABASE_URL"] == "postgresql://localhost/test"


def test_load_env_file_invalid_entry(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("INVALID_ENTRY", encoding="utf-8")

    from pynest.config import load_env_file

    with pytest.raises(ConfigurationException):
        load_env_file(env_file)


def test_load_env_file_missing(tmp_path):
    from pynest.config import load_env_file

    with pytest.raises(ConfigurationException):
        load_env_file(tmp_path / "missing.env")


def test_config_module_loads_environment_file(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "PYNEST_TEST_APP=PyNestTest\n",
        encoding="utf-8",
    )

    dynamic_module = ConfigModule.for_root(
        env_file=env_file,
    )

    container = Container()
    registry = ModuleRegistry(container)
    modules = registry.register(dynamic_module)

    config = registry.resolve(
        modules[-1],
        ConfigService,
    )

    assert config.get("PYNEST_TEST_APP") == "PyNestTest"


def test_config_module_uses_existing_environment(monkeypatch):
    monkeypatch.setenv("PYNEST_TEST_PORT", "9000")

    dynamic_module = ConfigModule.for_root(
        env_file=None,
    )

    container = Container()
    registry = ModuleRegistry(container)
    modules = registry.register(dynamic_module)

    config = registry.resolve(
        modules[-1],
        ConfigService,
    )

    assert config.get_int("PYNEST_TEST_PORT") == 9000


def test_config_module_load_function():
    def database_config():
        return {
            "database": {
                "host": "localhost",
                "port": 5432,
            }
        }

    dynamic_module = ConfigModule.for_root(
        env_file=None,
        load=(database_config,),
    )

    container = Container()
    registry = ModuleRegistry(container)
    modules = registry.register(dynamic_module)

    config = registry.resolve(
        modules[-1],
        ConfigService,
    )

    assert config.get("database.host") == "localhost"
    assert config.get_int("database.port") == 5432


def test_config_module_validation():
    def validate(values):
        if "PYNEST_REQUIRED_VALUE" not in values:
            raise ValueError("Required value missing")

        return values

    dynamic_module = ConfigModule.for_root(
        env_file=None,
        validate=validate,
    )

    container = Container()
    registry = ModuleRegistry(container)
    modules = registry.register(dynamic_module)

    with pytest.raises(ValueError):
        registry.resolve(modules[-1], ConfigService)


def test_config_module_rejects_invalid_loader():
    with pytest.raises(ConfigurationException):
        ConfigModule.for_root(
            env_file=None,
            load=("not-a-function",),
        )


def test_config_module_can_be_imported():
    dynamic_module = ConfigModule.for_root(
        env_file=None,
    )

    @Module(imports=(dynamic_module,))
    class AppModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)
    modules = registry.register(AppModule)

    config = registry.resolve(
        modules[-1],
        ConfigService,
    )

    assert isinstance(config, ConfigService)


def test_global_config_module_visibility(monkeypatch):
    monkeypatch.setenv("PYNEST_GLOBAL_TEST", "available")

    dynamic_module = ConfigModule.for_root(
        env_file=None,
        is_global=True,
    )

    @Module(imports=(dynamic_module,))
    class AppModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)
    modules = registry.register(AppModule)

    @Module()
    class FeatureModule:
        pass

    feature_modules = registry.register(FeatureModule)

    config = registry.resolve(
        feature_modules[-1],
        ConfigService,
    )

    assert config.get("PYNEST_GLOBAL_TEST") == "available"


def test_non_global_config_requires_import():
    dynamic_module = ConfigModule.for_root(
        env_file=None,
        is_global=False,
    )

    @Module(imports=(dynamic_module,))
    class AppModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)
    registry.register(AppModule)

    @Module()
    class FeatureModule:
        pass

    feature_modules = registry.register(FeatureModule)

    with pytest.raises(Exception):
        registry.resolve(
            feature_modules[-1],
            ConfigService,
        )


def test_config_service_is_singleton():
    dynamic_module = ConfigModule.for_root(
        env_file=None,
    )

    container = Container()
    registry = ModuleRegistry(container)
    modules = registry.register(dynamic_module)

    first = registry.resolve(modules[-1], ConfigService)
    second = registry.resolve(modules[-1], ConfigService)

    assert first is second


def test_existing_dynamic_module_compatibility():
    @Module()
    class ExistingModule:
        pass

    from pynest.decorators.module import DynamicModule

    dynamic_module = DynamicModule(
        module=ExistingModule,
    )

    container = Container()
    registry = ModuleRegistry(container)

    modules = registry.register(dynamic_module)

    assert modules
