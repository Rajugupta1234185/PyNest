from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from pynest.integrations.ratelimit import (
    MemoryRateLimitStore,
    RateLimitGuard,
    RateLimitOptions,
    RateLimitService,
    RedisRateLimitStore,
    Throttle,
)


class FakeRequest:
    def __init__(self, host="127.0.0.1"):
        self.client = SimpleNamespace(host=host)


class FakeHttpHost:
    def __init__(self, request):
        self.request = request

    def get_request(self):
        return self.request


class FakeContext:
    def __init__(self, request, handler=None, controller=None):
        self.request = request
        self.handler = handler
        self.controller = controller

    def switch_to_http(self):
        return FakeHttpHost(self.request)

    def get_handler(self):
        return self.handler

    def get_class(self):
        return self.controller


def policy(name, limit, ttl, strategy="fixed"):
    return {
        "name": name,
        "limit": limit,
        "ttl": ttl,
        "strategy": strategy,
    }


@pytest.mark.asyncio
async def test_memory_multi_policy_consumes_all_when_all_allow():
    store = MemoryRateLimitStore()

    results = await store.consume_many(
        "client-1",
        [
            policy("short", 5, 60),
            policy("long", 100, 3600),
        ],
    )

    assert len(results) == 2
    assert all(result.allowed for result in results)
    assert results[0].current == 1
    assert results[1].current == 1


@pytest.mark.asyncio
async def test_memory_multi_policy_does_not_consume_any_when_one_blocks():
    store = MemoryRateLimitStore()

    # Exhaust the short policy.
    await store.consume_many(
        "client-1",
        [policy("short", 1, 60)],
    )

    # The long policy must not be consumed when short rejects.
    results = await store.consume_many(
        "client-1",
        [
            policy("short", 1, 60),
            policy("long", 10, 3600),
        ],
    )

    assert results[0].allowed is False
    assert results[1].allowed is True
    assert results[1].current == 0


@pytest.mark.asyncio
async def test_memory_multi_policy_supports_different_strategies():
    store = MemoryRateLimitStore()

    results = await store.consume_many(
        "client-1",
        [
            policy("short", 5, 60, "fixed"),
            policy("long", 100, 3600, "sliding"),
        ],
    )

    assert all(result.allowed for result in results)


@pytest.mark.asyncio
async def test_memory_multi_policy_rejects_empty_policies():
    store = MemoryRateLimitStore()

    with pytest.raises(ValueError):
        await store.consume_many("client-1", [])


@pytest.mark.asyncio
async def test_service_consumes_multiple_policies():
    service = RateLimitService(
        store=MemoryRateLimitStore(),
        options=RateLimitOptions(),
    )

    results = await service.consume_many(
        "client-1",
        [
            policy("short", 5, 60),
            policy("long", 100, 3600),
        ],
    )

    assert len(results) == 2
    assert all(result.allowed for result in results)


@pytest.mark.asyncio
async def test_service_rejects_duplicate_policy_names():
    service = RateLimitService(
        store=MemoryRateLimitStore(),
        options=RateLimitOptions(),
    )

    with pytest.raises(ValueError):
        await service.consume_many(
            "client-1",
            [
                policy("short", 5, 60),
                policy("short", 10, 3600),
            ],
        )


def test_throttle_decorators_preserve_multiple_policies():
    @Throttle(name="short", limit=5, ttl=60)
    @Throttle(name="long", limit=100, ttl=3600)
    async def login():
        pass

    policies = login.__pynest_metadata__["ratelimit_policies"]

    assert len(policies) == 2
    assert {item["name"] for item in policies} == {
        "short",
        "long",
    }


def test_throttle_without_name_remains_supported():
    @Throttle(limit=5, ttl=60)
    async def endpoint():
        pass

    policies = endpoint.__pynest_metadata__["ratelimit_policies"]

    assert len(policies) == 1
    assert policies[0]["limit"] == 5
    assert policies[0]["ttl"] == 60


def test_throttle_same_name_replaces_previous_policy():
    @Throttle(name="short", limit=10, ttl=60)
    @Throttle(name="short", limit=5, ttl=60)
    async def endpoint():
        pass

    policies = endpoint.__pynest_metadata__["ratelimit_policies"]

    assert len(policies) == 1
    assert policies[0]["limit"] == 10


@pytest.mark.asyncio
async def test_guard_enforces_multiple_policies():
    service = RateLimitService(
        store=MemoryRateLimitStore(),
        options=RateLimitOptions(
            limit=100,
            ttl=3600,
        ),
    )

    @Throttle(name="short", limit=1, ttl=60)
    @Throttle(name="long", limit=10, ttl=3600)
    async def login():
        pass

    guard = RateLimitGuard(service)
    context = FakeContext(
        FakeRequest(),
        handler=login,
    )

    assert await guard.can_activate(context) is True

    with pytest.raises(HTTPException) as exc_info:
        await guard.can_activate(context)

    assert exc_info.value.status_code == 429


@pytest.mark.asyncio
async def test_guard_combines_controller_and_handler_policies():
    service = RateLimitService(
        store=MemoryRateLimitStore(),
        options=RateLimitOptions(
            limit=100,
            ttl=3600,
        ),
    )

    @Throttle(name="controller-policy", limit=10, ttl=60)
    class ExampleController:
        pass

    @Throttle(name="handler-policy", limit=1, ttl=60)
    async def endpoint():
        pass

    guard = RateLimitGuard(service)
    context = FakeContext(
        FakeRequest(),
        handler=endpoint,
        controller=ExampleController,
    )

    assert await guard.can_activate(context) is True

    with pytest.raises(HTTPException):
        await guard.can_activate(context)


@pytest.mark.asyncio
async def test_redis_multi_policy_uses_one_atomic_eval():
    client = SimpleNamespace(
        eval=AsyncMock(
            return_value=[
                2, 30000, 1,
                10, 120000, 1,
            ]
        )
    )

    store = RedisRateLimitStore(client)

    results = await store.consume_many(
        "client-1",
        [
            policy("short", 5, 60),
            policy("long", 100, 3600),
        ],
    )

    assert len(results) == 2
    assert all(result.allowed for result in results)
    assert results[0].current == 2
    assert results[1].current == 10

    client.eval.assert_awaited_once()


@pytest.mark.asyncio
async def test_redis_multi_policy_returns_rejected_policy():
    client = SimpleNamespace(
        eval=AsyncMock(
            return_value=[
                5, 12000, 0,
                10, 120000, 1,
            ]
        )
    )

    store = RedisRateLimitStore(client)

    results = await store.consume_many(
        "client-1",
        [
            policy("short", 5, 60),
            policy("long", 100, 3600),
        ],
    )

    assert results[0].allowed is False
    assert results[1].allowed is True
    assert results[1].current == 10