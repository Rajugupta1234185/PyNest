
import json
import fnmatch
from datetime import timedelta

import pytest
import pytest_asyncio

from pynest.core.container import Container
from pynest.core.module_registry import ModuleRegistry
from pynest.decorators.module import Module

from pynest.integrations.cache import CacheModule, CacheService
from pynest.integrations.redis import RedisModule


class FakeRedis:
    def __init__(self):
        self.data = {}
        self.ttls = {}
        self.closed = False

    async def get(self, key):
        return self.data.get(key)

    async def set(self, key, value, ex=None):
        self.data[key] = value
        self.ttls[key] = ex
        return True

    async def delete(self, *keys):
        deleted = 0

        for key in keys:
            if key in self.data:
                del self.data[key]
                self.ttls.pop(key, None)
                deleted += 1

        return deleted

    async def exists(self, key):
        return int(key in self.data)

    async def scan_iter(self, match=None):
        for key in list(self.data.keys()):
            if match is None or fnmatch.fnmatch(key, match):
                yield key

    async def aclose(self):
        self.closed = True


@pytest.fixture
def fake_redis(monkeypatch):
    import pynest.integrations.redis.redis_module as redis_impl

    instances = []

    class FakeRedisFactory(FakeRedis):

        def __init__(self, **kwargs):
            super().__init__()
            self.options = kwargs
            self.url = None
            instances.append(self)

        @classmethod
        def from_url(cls, url, **kwargs):
            instance = cls(**kwargs)
            instance.url = url
            return instance

    monkeypatch.setattr(
        redis_impl,
        "_load_redis",
        lambda: FakeRedisFactory,
    )

    return instances


def create_registry(module):
    registry = ModuleRegistry(Container())
    registry.register(module)
    return registry


@pytest_asyncio.fixture
async def cache_service(fake_redis):
    redis_module = RedisModule.for_root(
        url="redis://localhost:6379/0",
    )

    cache_module = CacheModule.for_root(
        prefix="test:cache",
        imports=(redis_module,),
    )

    registry = create_registry(cache_module)

    service = await registry.resolve_async(
        cache_module,
        CacheService,
    )

    return service


# ---------------------------------------------------------
# Module and dependency injection
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_cache_service_is_registered_and_injected(cache_service):
    assert isinstance(cache_service, CacheService)


@pytest.mark.asyncio
async def test_cache_module_supports_named_redis_connection(fake_redis):
    redis_module = RedisModule.for_root(
        name="analytics",
        url="redis://localhost:6380/0",
    )

    cache_module = CacheModule.for_root(
        redis_name="analytics",
        prefix="analytics:cache",
        imports=(redis_module,),
    )

    registry = create_registry(cache_module)

    service = await registry.resolve_async(
        cache_module,
        CacheService,
    )

    assert service.client.url == "redis://localhost:6380/0"


@pytest.mark.asyncio
async def test_cache_module_supports_global_registration(fake_redis):
    redis_module = RedisModule.for_root(
        url="redis://localhost:6379/0",
    )

    cache_module = CacheModule.for_root(
        imports=(redis_module,),
        is_global=True,
    )

    assert cache_module.global_module is True


# ---------------------------------------------------------
# Set and get
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_set_and_get_value(cache_service):
    result = await cache_service.set(
        "user:1",
        {"name": "Raju"},
    )

    assert result is True
    assert await cache_service.get("user:1") == {"name": "Raju"}


@pytest.mark.asyncio
async def test_cache_uses_configured_prefix(cache_service):
    await cache_service.set(
        "user:1",
        {"name": "Raju"},
    )

    assert "test:cache:user:1" in cache_service.client.data


@pytest.mark.asyncio
async def test_get_missing_key_returns_none(cache_service):
    assert await cache_service.get("missing") is None


@pytest.mark.asyncio
async def test_set_supports_string_values(cache_service):
    await cache_service.set("message", "hello")

    assert await cache_service.get("message") == "hello"


@pytest.mark.asyncio
async def test_set_supports_numeric_values(cache_service):
    await cache_service.set("count", 42)

    assert await cache_service.get("count") == 42


@pytest.mark.asyncio
async def test_set_supports_list_values(cache_service):
    value = [1, 2, 3]

    await cache_service.set("numbers", value)

    assert await cache_service.get("numbers") == value


@pytest.mark.asyncio
async def test_set_supports_boolean_and_none(cache_service):
    await cache_service.set("enabled", True)
    await cache_service.set("empty", None)

    assert await cache_service.get("enabled") is True
    assert await cache_service.get("empty") is None


@pytest.mark.asyncio
async def test_set_supports_unicode(cache_service):
    value = {"message": "नमस्ते"}

    await cache_service.set("unicode", value)

    assert await cache_service.get("unicode") == value


# ---------------------------------------------------------
# TTL
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_set_supports_integer_ttl(cache_service):
    await cache_service.set(
        "temporary",
        "value",
        ttl=60,
    )

    assert cache_service.client.ttls[
        "test:cache:temporary"
    ] == 60


@pytest.mark.asyncio
async def test_set_supports_timedelta_ttl(cache_service):
    ttl = timedelta(minutes=5)

    await cache_service.set(
        "temporary",
        "value",
        ttl=ttl,
    )

    assert cache_service.client.ttls[
        "test:cache:temporary"
    ] == ttl


@pytest.mark.asyncio
async def test_set_without_ttl(cache_service):
    await cache_service.set("permanent", "value")

    assert cache_service.client.ttls[
        "test:cache:permanent"
    ] is None


# ---------------------------------------------------------
# Delete and exists
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_delete_existing_key(cache_service):
    await cache_service.set(
        "user:1",
        {"name": "Raju"},
    )

    result = await cache_service.delete("user:1")

    assert result is True
    assert await cache_service.get("user:1") is None


@pytest.mark.asyncio
async def test_delete_missing_key_returns_false(cache_service):
    assert await cache_service.delete("missing") is False


@pytest.mark.asyncio
async def test_exists_returns_true_for_existing_key(cache_service):
    await cache_service.set(
        "user:1",
        {"name": "Raju"},
    )

    assert await cache_service.exists("user:1") is True


@pytest.mark.asyncio
async def test_exists_returns_false_for_missing_key(cache_service):
    assert await cache_service.exists("missing") is False


# ---------------------------------------------------------
# Clear and namespace isolation
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_clear_only_removes_current_prefix(cache_service):
    await cache_service.set(
        "user:1",
        {"name": "Raju"},
    )

    await cache_service.set(
        "user:2",
        {"name": "Daniel"},
    )

    await cache_service.client.set(
        "another:cache:user:3",
        json.dumps({"name": "Other"}),
    )

    deleted = await cache_service.clear()

    assert deleted == 2

    assert await cache_service.get("user:1") is None
    assert await cache_service.get("user:2") is None

    assert "another:cache:user:3" in cache_service.client.data


@pytest.mark.asyncio
async def test_clear_returns_zero_when_cache_is_empty(cache_service):
    assert await cache_service.clear() == 0


# ---------------------------------------------------------
# Configuration validation
# ---------------------------------------------------------

def test_empty_prefix_is_rejected():
    with pytest.raises(ValueError):
        CacheModule.for_root(prefix="")


def test_whitespace_prefix_is_rejected():
    with pytest.raises(ValueError):
        CacheModule.for_root(prefix="   ")


def test_invalid_redis_name_is_rejected():
    with pytest.raises(ValueError):
        CacheModule.for_root(redis_name="")


def test_invalid_global_setting_is_rejected():
    with pytest.raises(TypeError):
        CacheModule.for_root(is_global="yes")


def test_imports_must_be_tuple():
    with pytest.raises(TypeError):
        CacheModule.for_root(imports=[])


def test_cache_service_rejects_empty_prefix():
    with pytest.raises(ValueError):
        CacheService(FakeRedis(), prefix="")


def test_cache_service_rejects_colon_only_prefix():
    with pytest.raises(ValueError):
        CacheService(FakeRedis(), prefix="::")


# ---------------------------------------------------------
# Key validation
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_empty_cache_key_is_rejected(cache_service):
    with pytest.raises(ValueError):
        await cache_service.get("")


@pytest.mark.asyncio
async def test_empty_key_is_rejected_for_set(cache_service):
    with pytest.raises(ValueError):
        await cache_service.set("", "value")


# ---------------------------------------------------------
# TTL validation
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_invalid_ttl_is_rejected(cache_service):
    with pytest.raises(ValueError):
        await cache_service.set("key", "value", ttl=0)

    with pytest.raises(ValueError):
        await cache_service.set("key", "value", ttl=-10)


@pytest.mark.asyncio
async def test_boolean_ttl_is_rejected(cache_service):
    with pytest.raises(TypeError):
        await cache_service.set("key", "value", ttl=True)


@pytest.mark.asyncio
async def test_float_ttl_is_rejected(cache_service):
    with pytest.raises(TypeError):
        await cache_service.set("key", "value", ttl=1.5)


@pytest.mark.asyncio
async def test_invalid_timedelta_ttl_is_rejected(cache_service):
    with pytest.raises(ValueError):
        await cache_service.set(
            "key",
            "value",
            ttl=timedelta(seconds=0),
        )


# ---------------------------------------------------------
# JSON serialization validation
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_non_json_serializable_value_is_rejected(cache_service):
    with pytest.raises(TypeError):
        await cache_service.set("key", object())


@pytest.mark.asyncio
async def test_nan_value_is_rejected(cache_service):
    with pytest.raises(ValueError):
        await cache_service.set("key", float("nan"))
