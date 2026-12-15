
import pytest

from pynest.core.container import Container
from pynest.core.module_registry import ModuleRegistry

from pynest.database.database_tokens import (
    get_database_service_token,
)

from pynest.decorators.module import (
    Module,
    Provider,
)

from pynest.integrations.redis import (
    RedisModule,
    get_redis_client_token,
    ping_redis,
)

import pynest.integrations.redis.redis_module as redis_module_impl

from pynest.integrations.redis.redis_module import (
    _build_dynamic_module,
)

from pynest.integrations.redis.redis_options import RedisOptions


CONFIG_TOKEN = "REDIS_TEST_CONFIG"


class FakeRedis:

    instances = []

    def __init__(self, **kwargs):
        self.options = kwargs
        self.url = None
        self.closed = False
        self.ping_result = True

        self.__class__.instances.append(self)

    @classmethod
    def from_url(cls, url, **kwargs):
        instance = cls(**kwargs)
        instance.url = url
        return instance

    async def aclose(self):
        self.closed = True

    async def ping(self):
        return self.ping_result


@pytest.fixture
def fake_redis(monkeypatch):

    FakeRedis.instances.clear()

    monkeypatch.setattr(
        redis_module_impl,
        "_load_redis",
        lambda: FakeRedis,
    )

    return FakeRedis.instances


def create_registry(module):

    registry = ModuleRegistry(Container())
    registry.register(module)

    return registry


@pytest.mark.asyncio
async def test_redis_client_is_registered_and_injected(fake_redis):

    module = RedisModule.for_root(
        url="redis://localhost:6379",
    )

    registry = create_registry(module)

    client = await registry.resolve_async(
        module,
        get_redis_client_token(),
    )

    assert isinstance(client, FakeRedis)
    assert client.url == "redis://localhost:6379"


@pytest.mark.asyncio
async def test_redis_client_options_are_forwarded(fake_redis):

    module = RedisModule.for_root(
        url="redis://localhost:6379",
        client_options={
            "decode_responses": True,
            "socket_timeout": 5,
        },
    )

    registry = create_registry(module)

    client = await registry.resolve_async(
        module,
        get_redis_client_token(),
    )

    assert client.options["decode_responses"] is True
    assert client.options["socket_timeout"] == 5


@pytest.mark.asyncio
async def test_factory_can_return_url(fake_redis):

    def create_config():
        return "redis://localhost:6380"

    module = RedisModule.for_root_async(
        use_factory=create_config,
    )

    registry = create_registry(module)

    client = await registry.resolve_async(
        module,
        get_redis_client_token(),
    )

    assert client.url == "redis://localhost:6380"


@pytest.mark.asyncio
async def test_async_factory_is_supported(fake_redis):

    async def create_config():
        return "redis://localhost:6381"

    module = RedisModule.for_root_async(
        use_factory=create_config,
    )

    registry = create_registry(module)

    client = await registry.resolve_async(
        module,
        get_redis_client_token(),
    )

    assert client.url == "redis://localhost:6381"


@pytest.mark.asyncio
async def test_factory_can_return_client_options(fake_redis):

    def create_config():
        return {
            "host": "localhost",
            "port": 6382,
            "db": 2,
            "decode_responses": True,
        }

    module = RedisModule.for_root_async(
        use_factory=create_config,
    )

    registry = create_registry(module)

    client = await registry.resolve_async(
        module,
        get_redis_client_token(),
    )

    assert client.url is None
    assert client.options["host"] == "localhost"
    assert client.options["port"] == 6382
    assert client.options["db"] == 2
    assert client.options["decode_responses"] is True


@pytest.mark.asyncio
async def test_factory_can_return_url_and_options(fake_redis):

    def create_config():
        return {
            "url": "redis://localhost:6383",
            "decode_responses": True,
        }

    module = RedisModule.for_root_async(
        use_factory=create_config,
        client_options={
            "socket_timeout": 3,
        },
    )

    registry = create_registry(module)

    client = await registry.resolve_async(
        module,
        get_redis_client_token(),
    )

    assert client.url == "redis://localhost:6383"
    assert client.options["decode_responses"] is True
    assert client.options["socket_timeout"] == 3


@pytest.mark.asyncio
async def test_factory_can_receive_injected_dependencies(fake_redis):

    @Module(
        providers=(
            Provider(
                provide=CONFIG_TOKEN,
                use_value={
                    "url": "redis://localhost:6384",
                },
            ),
        ),
        exports=(CONFIG_TOKEN,),
    )
    class ConfigModule:
        pass

    def create_config(config):
        return config

    redis_module = RedisModule.for_root_async(
        use_factory=create_config,
        inject=(CONFIG_TOKEN,),
        imports=(ConfigModule,),
    )

    registry = create_registry(redis_module)

    client = await registry.resolve_async(
        redis_module,
        get_redis_client_token(),
    )

    assert client.url == "redis://localhost:6384"


@pytest.mark.asyncio
async def test_sync_factory_is_supported(fake_redis):

    def create_config():
        return {
            "host": "127.0.0.1",
            "port": 6385,
        }

    module = RedisModule.for_root_async(
        use_factory=create_config,
    )

    registry = create_registry(module)

    client = await registry.resolve_async(
        module,
        get_redis_client_token(),
    )

    assert client.options["host"] == "127.0.0.1"
    assert client.options["port"] == 6385


@pytest.mark.asyncio
async def test_named_redis_connections_are_supported(fake_redis):

    module = RedisModule.for_root(
        name="analytics",
        url="redis://localhost:6386",
    )

    registry = create_registry(module)

    client = await registry.resolve_async(
        module,
        get_redis_client_token("analytics"),
    )

    assert client.url == "redis://localhost:6386"


@pytest.mark.asyncio
async def test_multiple_redis_connections_are_independent(fake_redis):

    primary = RedisModule.for_root(
        name="primary",
        url="redis://localhost:6379",
    )

    analytics = RedisModule.for_root(
        name="analytics",
        url="redis://localhost:6380",
    )

    @Module(imports=(primary, analytics))
    class AppModule:
        pass

    registry = create_registry(AppModule)

    primary_client = await registry.resolve_async(
        primary,
        get_redis_client_token("primary"),
    )

    analytics_client = await registry.resolve_async(
        analytics,
        get_redis_client_token("analytics"),
    )

    assert primary_client is not analytics_client
    assert primary_client.url == "redis://localhost:6379"
    assert analytics_client.url == "redis://localhost:6380"


@pytest.mark.asyncio
async def test_redis_client_is_closed_by_database_service(fake_redis):

    module = RedisModule.for_root(
        url="redis://localhost:6379",
    )

    registry = create_registry(module)

    database_module = module.imports[0]

    service = await registry.resolve_async(
        database_module,
        get_database_service_token(),
    )

    client = service.client

    await service.on_destroy()

    assert client.closed is True


@pytest.mark.asyncio
async def test_redis_health_check_uses_native_ping():

    client = FakeRedis()

    assert await ping_redis(client) is True


@pytest.mark.asyncio
async def test_redis_health_check_rejects_failed_response():

    client = FakeRedis()
    client.ping_result = False

    with pytest.raises(RuntimeError, match="health check failed"):
        await ping_redis(client)


@pytest.mark.asyncio
async def test_redis_health_check_rejects_invalid_response():

    client = FakeRedis()
    client.ping_result = "INVALID"

    with pytest.raises(RuntimeError, match="health check failed"):
        await ping_redis(client)


def test_invalid_connection_name_is_rejected():

    with pytest.raises(ValueError):
        RedisModule.for_root(
            name="",
            url="redis://localhost:6379",
        )


def test_empty_url_is_rejected():

    with pytest.raises(ValueError):
        RedisModule.for_root(url="")


def test_missing_url_and_factory_are_rejected():

    with pytest.raises(ValueError):
        _build_dynamic_module(RedisOptions())


def test_url_and_factory_cannot_both_be_provided():

    with pytest.raises(ValueError):
        _build_dynamic_module(
            RedisOptions(
                url="redis://localhost:6379",
                use_factory=lambda: "redis://localhost:6380",
            )
        )


def test_factory_must_be_callable():

    with pytest.raises(TypeError):
        _build_dynamic_module(
            RedisOptions(use_factory="invalid")
        )


def test_inject_requires_factory():

    with pytest.raises(ValueError):
        _build_dynamic_module(
            RedisOptions(
                url="redis://localhost:6379",
                inject=(CONFIG_TOKEN,),
            )
        )


def test_invalid_client_options_are_rejected():

    with pytest.raises(TypeError):
        _build_dynamic_module(
            RedisOptions(
                url="redis://localhost:6379",
                client_options=[],
            )
        )


def test_url_cannot_be_repeated_in_client_options():

    with pytest.raises(ValueError):
        _build_dynamic_module(
            RedisOptions(
                url="redis://localhost:6379",
                client_options={
                    "url": "redis://localhost:6380",
                },
            )
        )


def test_invalid_global_setting_is_rejected():

    with pytest.raises(TypeError):
        _build_dynamic_module(
            RedisOptions(
                url="redis://localhost:6379",
                is_global="yes",
            )
        )


def test_redis_token_requires_valid_connection_name():

    with pytest.raises(ValueError):
        get_redis_client_token("")


@pytest.mark.asyncio
async def test_factory_mapping_is_not_mutated(fake_redis):

    configuration = {
        "url": "redis://localhost:6387",
        "decode_responses": True,
    }

    original = configuration.copy()

    module = RedisModule.for_root_async(
        use_factory=lambda: configuration,
    )

    registry = create_registry(module)

    await registry.resolve_async(
        module,
        get_redis_client_token(),
    )

    assert configuration == original
