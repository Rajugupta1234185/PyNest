import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from pynest.integrations.ratelimit import (
    MemoryRateLimitStore,
    RateLimitGuard,
    RateLimitModule,
    RateLimitOptions,
    RateLimitService,
    RedisRateLimitStore,
    RateLimitStore,
    SkipThrottle,
    Throttle,
)


# ---------------------------------------------------------
# Helpers
# ---------------------------------------------------------


class FakeRequest:
    def __init__(self, host="127.0.0.1"):
        self.client = SimpleNamespace(host=host)


class FakeHttpHost:
    def __init__(self, request):
        self.request = request

    def get_request(self):
        return self.request


class FakeExecutionContext:
    def __init__(
        self,
        request,
        *,
        handler=None,
        controller=None,
    ):
        self.handler = handler
        self.controller = controller
        self.http_host = FakeHttpHost(request)

    def switch_to_http(self):
        return self.http_host

    def get_handler(self):
        return self.handler

    def get_class(self):
        return self.controller

    def get_metadata(self, key, default=None):
        handler_metadata = getattr(
            self.handler,
            "__pynest_metadata__",
            {},
        )

        if key in handler_metadata:
            return handler_metadata[key]

        controller_metadata = getattr(
            self.controller,
            "__pynest_metadata__",
            {},
        )

        return controller_metadata.get(key, default)


# ---------------------------------------------------------
# Options
# ---------------------------------------------------------


def test_default_options():
    options = RateLimitOptions()

    assert options.limit == 100
    assert options.ttl == 60
    assert options.storage == "memory"
    assert options.strategy == "fixed"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"limit": 0},
        {"limit": -1},
        {"limit": True},
        {"ttl": 0},
        {"ttl": -1},
        {"ttl": True},
        {"storage": "unknown"},
        {"strategy": "unknown"},
        {"prefix": ""},
        {"redis_name": ""},
    ],
)
def test_invalid_options_are_rejected(kwargs):
    with pytest.raises(ValueError):
        RateLimitOptions(**kwargs)


@pytest.mark.parametrize("client_identifier", ["ip", "connection", "user"])
def test_client_identifier_options_accept_supported_strategies(client_identifier):
    assert RateLimitOptions(client_identifier=client_identifier).client_identifier == client_identifier


def test_client_identifier_options_reject_unknown_strategy():
    with pytest.raises(ValueError):
        RateLimitOptions(client_identifier="payload")


# ---------------------------------------------------------
# Decorators
# ---------------------------------------------------------


def test_throttle_sets_handler_metadata():
    @Throttle(limit=5, ttl=60)
    async def handler():
        pass

    policies = handler.__pynest_metadata__["ratelimit_policies"]

    assert len(policies) == 1
    assert policies[0] == {
        "name": "limit-5-ttl-60",
        "limit": 5,
        "ttl": 60,
    }


def test_throttle_sets_controller_metadata():
    @Throttle(limit=20, ttl=120)
    class ExampleController:
        pass

    policies = ExampleController.__pynest_metadata__["ratelimit_policies"]

    assert len(policies) == 1
    assert policies[0] == {
        "name": "limit-20-ttl-120",
        "limit": 20,
        "ttl": 120,
    }


def test_skip_throttle_sets_metadata():
    @SkipThrottle()
    async def handler():
        pass

    assert handler.__pynest_metadata__["ratelimit_skip"] is True


@pytest.mark.parametrize(
    "kwargs",
    [
        {"limit": 0, "ttl": 60},
        {"limit": 5, "ttl": 0},
        {"limit": True, "ttl": 60},
        {"limit": 5, "ttl": False},
    ],
)
def test_throttle_rejects_invalid_values(kwargs):
    with pytest.raises(ValueError):
        Throttle(**kwargs)


# ---------------------------------------------------------
# Memory store - fixed window
# ---------------------------------------------------------


@pytest.mark.asyncio
async def test_memory_fixed_window_allows_requests_within_limit():
    store = MemoryRateLimitStore()

    first = await store.consume(
        "client-1",
        limit=2,
        ttl=60,
        strategy="fixed",
    )

    second = await store.consume(
        "client-1",
        limit=2,
        ttl=60,
        strategy="fixed",
    )

    assert first.allowed is True
    assert first.remaining == 1

    assert second.allowed is True
    assert second.remaining == 0


@pytest.mark.asyncio
async def test_memory_fixed_window_blocks_after_limit():
    store = MemoryRateLimitStore()

    for _ in range(2):
        await store.consume(
            "client-1",
            limit=2,
            ttl=60,
            strategy="fixed",
        )

    result = await store.consume(
        "client-1",
        limit=2,
        ttl=60,
        strategy="fixed",
    )

    assert result.allowed is False
    assert result.remaining == 0
    assert result.retry_after > 0


@pytest.mark.asyncio
async def test_memory_fixed_window_isolates_keys():
    store = MemoryRateLimitStore()

    await store.consume(
        "client-1",
        limit=1,
        ttl=60,
        strategy="fixed",
    )

    result = await store.consume(
        "client-2",
        limit=1,
        ttl=60,
        strategy="fixed",
    )

    assert result.allowed is True


@pytest.mark.asyncio
async def test_memory_store_is_atomic_for_concurrent_requests():
    store = MemoryRateLimitStore()
    results = await asyncio.gather(*(
        store.consume("one-client", limit=7, ttl=60, strategy="fixed")
        for _ in range(30)
    ))

    assert sum(result.allowed for result in results) == 7


# ---------------------------------------------------------
# Memory store - sliding window
# ---------------------------------------------------------


@pytest.mark.asyncio
async def test_memory_sliding_window_blocks_after_limit():
    store = MemoryRateLimitStore()

    for _ in range(2):
        await store.consume(
            "client-1",
            limit=2,
            ttl=60,
            strategy="sliding",
        )

    result = await store.consume(
        "client-1",
        limit=2,
        ttl=60,
        strategy="sliding",
    )

    assert result.allowed is False
    assert result.remaining == 0
    assert result.retry_after > 0


@pytest.mark.asyncio
async def test_memory_sliding_window_isolates_keys():
    store = MemoryRateLimitStore()

    await store.consume(
        "client-1",
        limit=1,
        ttl=60,
        strategy="sliding",
    )

    result = await store.consume(
        "client-2",
        limit=1,
        ttl=60,
        strategy="sliding",
    )

    assert result.allowed is True


@pytest.mark.asyncio
async def test_memory_store_rejects_unknown_strategy():
    store = MemoryRateLimitStore()

    with pytest.raises(ValueError):
        await store.consume(
            "client-1",
            limit=5,
            ttl=60,
            strategy="unknown",
        )


# ---------------------------------------------------------
# Service
# ---------------------------------------------------------


@pytest.mark.asyncio
async def test_service_uses_default_options():
    store = MemoryRateLimitStore()
    service = RateLimitService(
        store=store,
        options=RateLimitOptions(limit=2, ttl=60),
    )

    result = await service.consume("client-1")

    assert result.allowed is True
    assert result.limit == 2
    assert result.remaining == 1


@pytest.mark.asyncio
async def test_service_accepts_policy_override():
    store = MemoryRateLimitStore()
    service = RateLimitService(
        store=store,
        options=RateLimitOptions(limit=100, ttl=60),
    )

    result = await service.consume(
        "client-1",
        limit=1,
        ttl=30,
    )

    assert result.limit == 1
    assert result.allowed is True


@pytest.mark.asyncio
async def test_service_rejects_invalid_override():
    store = MemoryRateLimitStore()
    service = RateLimitService(
        store=store,
        options=RateLimitOptions(),
    )

    with pytest.raises(ValueError):
        await service.consume("client-1", limit=0)


# ---------------------------------------------------------
# Guard
# ---------------------------------------------------------


@pytest.mark.asyncio
async def test_guard_allows_requests_within_limit():
    service = RateLimitService(
        store=MemoryRateLimitStore(),
        options=RateLimitOptions(limit=2, ttl=60),
    )

    guard = RateLimitGuard(service)
    context = FakeExecutionContext(FakeRequest())

    assert await guard.can_activate(context) is True
    assert await guard.can_activate(context) is True


@pytest.mark.asyncio
async def test_guard_raises_429_after_limit():
    service = RateLimitService(
        store=MemoryRateLimitStore(),
        options=RateLimitOptions(limit=1, ttl=60),
    )

    guard = RateLimitGuard(service)
    context = FakeExecutionContext(FakeRequest())

    assert await guard.can_activate(context) is True

    with pytest.raises(HTTPException) as exc_info:
        await guard.can_activate(context)

    assert exc_info.value.status_code == 429
    assert "Retry-After" in exc_info.value.headers
    assert exc_info.value.headers["X-RateLimit-Limit"] == "1"
    assert exc_info.value.headers["X-RateLimit-Remaining"] == "0"


@pytest.mark.asyncio
async def test_guard_uses_handler_throttle_override():
    service = RateLimitService(
        store=MemoryRateLimitStore(),
        options=RateLimitOptions(limit=100, ttl=60),
    )

    @Throttle(limit=1, ttl=60)
    async def handler():
        pass

    guard = RateLimitGuard(service)

    context = FakeExecutionContext(
        FakeRequest(),
        handler=handler,
    )

    assert await guard.can_activate(context) is True

    with pytest.raises(HTTPException) as exc_info:
        await guard.can_activate(context)

    assert exc_info.value.status_code == 429


@pytest.mark.asyncio
async def test_guard_skips_handler_marked_skip_throttle():
    service = RateLimitService(
        store=MemoryRateLimitStore(),
        options=RateLimitOptions(limit=1, ttl=60),
    )

    @SkipThrottle()
    async def handler():
        pass

    guard = RateLimitGuard(service)

    context = FakeExecutionContext(
        FakeRequest(),
        handler=handler,
    )

    assert await guard.can_activate(context) is True
    assert await guard.can_activate(context) is True


@pytest.mark.asyncio
async def test_guard_uses_controller_throttle_metadata():
    service = RateLimitService(
        store=MemoryRateLimitStore(),
        options=RateLimitOptions(limit=100, ttl=60),
    )

    @Throttle(limit=1, ttl=60)
    class ExampleController:
        pass

    guard = RateLimitGuard(service)

    context = FakeExecutionContext(
        FakeRequest(),
        controller=ExampleController,
    )

    assert await guard.can_activate(context) is True

    with pytest.raises(HTTPException) as exc_info:
        await guard.can_activate(context)

    assert exc_info.value.status_code == 429


@pytest.mark.asyncio
async def test_guard_supports_custom_key_function():
    options = RateLimitOptions(
        limit=1,
        ttl=60,
        key_func=lambda request: "custom-client",
    )

    service = RateLimitService(
        store=MemoryRateLimitStore(),
        options=options,
    )

    guard = RateLimitGuard(service)
    context = FakeExecutionContext(FakeRequest(host="10.0.0.1"))

    assert await guard.can_activate(context) is True

    with pytest.raises(HTTPException):
        await guard.can_activate(context)


# ---------------------------------------------------------
# Redis store
# ---------------------------------------------------------


@pytest.mark.asyncio
async def test_redis_fixed_window_uses_atomic_script():
    client = SimpleNamespace(
        eval=AsyncMock(return_value=[2, 30000, 1])
    )

    store = RedisRateLimitStore(
        client,
        prefix="test:ratelimit",
    )

    result = await store.consume(
        "client-1",
        limit=5,
        ttl=60,
        strategy="fixed",
    )

    assert result.allowed is True
    assert result.current == 2
    assert result.remaining == 3

    client.eval.assert_awaited_once()


@pytest.mark.asyncio
async def test_redis_fixed_window_blocks_over_limit():
    client = SimpleNamespace(
        eval=AsyncMock(return_value=[6, 30000, 0])
    )

    store = RedisRateLimitStore(client)

    result = await store.consume(
        "client-1",
        limit=5,
        ttl=60,
        strategy="fixed",
    )

    assert result.allowed is False
    assert result.remaining == 0


@pytest.mark.asyncio
async def test_redis_sliding_window_uses_atomic_script():
    client = SimpleNamespace(
        eval=AsyncMock(return_value=[3, 15000, 1])
    )

    store = RedisRateLimitStore(client)

    result = await store.consume(
        "client-1",
        limit=5,
        ttl=60,
        strategy="sliding",
    )

    assert result.allowed is True
    assert result.current == 3
    assert result.remaining == 2
    assert result.retry_after == 15


@pytest.mark.asyncio
async def test_redis_sliding_window_blocks_over_limit():
    client = SimpleNamespace(
        eval=AsyncMock(return_value=[5, 12000, 0])
    )

    store = RedisRateLimitStore(client)

    result = await store.consume(
        "client-1",
        limit=5,
        ttl=60,
        strategy="sliding",
    )

    assert result.allowed is False
    assert result.remaining == 0
    assert result.retry_after == 12


# ---------------------------------------------------------
# Dynamic module
# ---------------------------------------------------------


def test_rate_limit_module_registers_memory_providers():
    dynamic_module = RateLimitModule.for_root(
        limit=20,
        ttl=60,
        storage="memory",
    )

    assert dynamic_module.module is RateLimitModule
    assert RateLimitGuard in dynamic_module.exports
    assert RateLimitService in dynamic_module.exports

    provider_tokens = {
        provider.provide
        for provider in dynamic_module.providers
    }

    assert RateLimitOptions in provider_tokens
    assert RateLimitService in provider_tokens
    assert RateLimitGuard in provider_tokens


def test_rate_limit_module_rejects_invalid_configuration():
    with pytest.raises(ValueError):
        RateLimitModule.for_root(
            limit=0,
            ttl=60,
        )


def test_rate_limit_module_accepts_redis_configuration():
    dynamic_module = RateLimitModule.for_root(
        storage="redis",
        redis_name="default",
    )

    provider_tokens = {
        provider.provide
        for provider in dynamic_module.providers
    }

    assert RateLimitStore in provider_tokens
    assert RateLimitGuard in provider_tokens
