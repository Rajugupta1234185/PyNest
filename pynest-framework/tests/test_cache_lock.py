
import asyncio
import os
import uuid
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio

from pynest.integrations.cache.cache_service import (
    CacheLockLease,
    CacheService,
)


# ---------------------------------------------------------------------------
# Unit tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_acquire_lock_lease_returns_fencing_token():
    client = AsyncMock()
    client.eval.return_value = 1

    cache = CacheService(client, prefix="test")

    lease = await cache.acquire_lock_lease("resource")

    assert isinstance(lease, CacheLockLease)
    assert lease.token
    assert lease.fencing_token == 1
    client.eval.assert_awaited_once()


@pytest.mark.asyncio
async def test_acquire_lock_lease_returns_none_when_locked():
    client = AsyncMock()
    client.eval.return_value = None

    cache = CacheService(client, prefix="test")

    lease = await cache.acquire_lock_lease("resource")

    assert lease is None


@pytest.mark.asyncio
async def test_renew_lock_lease():
    client = AsyncMock()
    client.eval.return_value = 1

    cache = CacheService(client, prefix="test")
    lease = CacheLockLease(token="owner-token", fencing_token=1)

    result = await cache.renew_lock_lease(
        "resource",
        lease,
        timeout=30,
    )

    assert result is True
    client.eval.assert_awaited_once()


@pytest.mark.asyncio
async def test_renew_lock_lease_returns_false_for_non_owner():
    client = AsyncMock()
    client.eval.return_value = 0

    cache = CacheService(client, prefix="test")
    lease = CacheLockLease(token="wrong-token", fencing_token=1)

    result = await cache.renew_lock_lease("resource", lease)

    assert result is False


@pytest.mark.asyncio
async def test_release_lock_lease():
    client = AsyncMock()
    client.eval.return_value = 1

    cache = CacheService(client, prefix="test")
    lease = CacheLockLease(token="owner-token", fencing_token=1)

    result = await cache.release_lock_lease("resource", lease)

    assert result is True
    client.eval.assert_awaited_once()


@pytest.mark.asyncio
async def test_release_lock_lease_does_not_release_another_owner():
    client = AsyncMock()
    client.eval.return_value = 0

    cache = CacheService(client, prefix="test")
    lease = CacheLockLease(token="wrong-token", fencing_token=1)

    result = await cache.release_lock_lease("resource", lease)

    assert result is False


@pytest.mark.asyncio
async def test_set_if_lock_owner():
    client = AsyncMock()
    client.eval.return_value = 1

    cache = CacheService(client, prefix="test")
    lease = CacheLockLease(token="owner-token", fencing_token=1)

    result = await cache.set_if_lock_owner(
        "resource",
        {"status": "completed"},
        lease,
        ttl=60,
    )

    assert result is True
    client.eval.assert_awaited_once()


@pytest.mark.asyncio
async def test_set_if_lock_owner_rejects_stale_owner():
    client = AsyncMock()
    client.eval.return_value = 0

    cache = CacheService(client, prefix="test")
    stale_lease = CacheLockLease(
        token="old-token",
        fencing_token=1,
    )

    result = await cache.set_if_lock_owner(
        "resource",
        {"status": "stale"},
        stale_lease,
    )

    assert result is False


@pytest.mark.asyncio
async def test_set_if_lock_owner_supports_timedelta():
    from datetime import timedelta

    client = AsyncMock()
    client.eval.return_value = 1

    cache = CacheService(client, prefix="test")
    lease = CacheLockLease(token="owner-token", fencing_token=1)

    result = await cache.set_if_lock_owner(
        "resource",
        {"value": 123},
        lease,
        ttl=timedelta(seconds=30),
    )

    assert result is True
    client.eval.assert_awaited_once()


@pytest.mark.asyncio
async def test_set_if_lock_owner_supports_no_expiration():
    client = AsyncMock()
    client.eval.return_value = 1

    cache = CacheService(client, prefix="test")
    lease = CacheLockLease(token="owner-token", fencing_token=1)

    result = await cache.set_if_lock_owner(
        "resource",
        {"value": 123},
        lease,
        ttl=None,
    )

    assert result is True
    client.eval.assert_awaited_once()


# ---------------------------------------------------------------------------
# Real Redis integration fixture
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def real_redis_cache():
    redis_url = os.getenv("PYNEST_TEST_REDIS_URL")

    if not redis_url:
        pytest.skip(
            "Set PYNEST_TEST_REDIS_URL to run Redis integration tests."
        )

    from redis.asyncio import Redis

    client = Redis.from_url(
        redis_url,
        decode_responses=True,
    )

    prefix = f"pynest-lock-test:{uuid.uuid4().hex}"

    cache_one = CacheService(
        client,
        prefix=prefix,
    )
    cache_two = CacheService(
        client,
        prefix=prefix,
    )

    try:
        yield cache_one, cache_two
    finally:
        await cache_one.clear()
        await client.aclose()


# ---------------------------------------------------------------------------
# Redis integration tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_two_instances_cannot_acquire_same_lock(real_redis_cache):
    cache_one, cache_two = real_redis_cache

    results = await asyncio.gather(
        cache_one.acquire_lock_lease("shared-resource", timeout=30),
        cache_two.acquire_lock_lease("shared-resource", timeout=30),
    )

    acquired = [lease for lease in results if lease is not None]

    assert len(acquired) == 1

    await cache_one.release_lock_lease(
        "shared-resource",
        acquired[0],
    )


@pytest.mark.asyncio
async def test_lock_renewal_and_release_across_instances(
    real_redis_cache,
):
    cache_one, cache_two = real_redis_cache

    lease = await cache_one.acquire_lock_lease(
        "shared-resource",
        timeout=5,
    )

    assert lease is not None

    renewed = await cache_two.renew_lock_lease(
        "shared-resource",
        lease,
        timeout=30,
    )

    assert renewed is True

    released = await cache_two.release_lock_lease(
        "shared-resource",
        lease,
    )

    assert released is True

    # Once released, another instance can acquire the lock.
    second_lease = await cache_two.acquire_lock_lease(
        "shared-resource",
        timeout=30,
    )

    assert second_lease is not None

    await cache_two.release_lock_lease(
        "shared-resource",
        second_lease,
    )


@pytest.mark.asyncio
async def test_fencing_rejects_old_instance_write(real_redis_cache):
    cache_one, cache_two = real_redis_cache

    first_lease = await cache_one.acquire_lock_lease(
        "shared-resource",
        timeout=30,
    )

    assert first_lease is not None

    released = await cache_one.release_lock_lease(
        "shared-resource",
        first_lease,
    )

    assert released is True

    second_lease = await cache_two.acquire_lock_lease(
        "shared-resource",
        timeout=30,
    )

    assert second_lease is not None

    assert second_lease.fencing_token > first_lease.fencing_token

    # The old owner must not overwrite the new owner's cache value.
    stale_write = await cache_one.set_if_lock_owner(
        "shared-resource",
        {"owner": "old"},
        first_lease,
    )

    assert stale_write is False

    # The current owner is allowed to write.
    current_write = await cache_two.set_if_lock_owner(
        "shared-resource",
        {"owner": "new"},
        second_lease,
    )

    assert current_write is True

    value = await cache_one.get("shared-resource")

    assert value == {"owner": "new"}

    await cache_two.release_lock_lease(
        "shared-resource",
        second_lease,
    )
