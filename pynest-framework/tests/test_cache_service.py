
import json
from datetime import timedelta
from unittest.mock import AsyncMock

import pytest

from pynest.integrations.cache.cache_service import CacheService


@pytest.fixture
def redis_client():
    client = AsyncMock()
    client.get = AsyncMock(return_value=None)
    client.set = AsyncMock(return_value=True)
    client.delete = AsyncMock(return_value=1)
    client.exists = AsyncMock(return_value=1)

    async def empty_scan(**kwargs):
        for key in []:
            yield key

    client.scan_iter = empty_scan

    return client


@pytest.fixture
def cache(redis_client):
    return CacheService(
        client=redis_client,
        prefix="test:cache",
    )


# ---------------------------------------------------------
# Initialization
# ---------------------------------------------------------

def test_default_prefix():
    client = AsyncMock()

    cache = CacheService(client)

    assert cache.prefix == "pynest:cache"


def test_custom_prefix(redis_client):
    cache = CacheService(redis_client, prefix="my:cache")

    assert cache.prefix == "my:cache"


@pytest.mark.parametrize(
    "prefix",
    [
        "",
        " ",
        None,
    ],
)
def test_invalid_prefix_raises_value_error(redis_client, prefix):
    with pytest.raises(ValueError):
        CacheService(redis_client, prefix=prefix)


def test_prefix_containing_only_colons_is_invalid(redis_client):
    with pytest.raises(ValueError):
        CacheService(redis_client, prefix=":::")


# ---------------------------------------------------------
# Key building
# ---------------------------------------------------------

def test_build_key(cache):
    assert cache._build_key("users") == "test:cache:users"


def test_build_key_strips_whitespace(cache):
    assert cache._build_key(" users ") == "test:cache:users"


@pytest.mark.parametrize(
    "key",
    [
        "",
        " ",
        None,
        123,
    ],
)
def test_invalid_key_raises_value_error(cache, key):
    with pytest.raises(ValueError):
        cache._build_key(key)


# ---------------------------------------------------------
# TTL validation
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "ttl",
    [
        None,
        10,
        timedelta(seconds=10),
    ],
)
def test_valid_ttl(cache, ttl):
    assert cache._validate_ttl(ttl) == ttl


@pytest.mark.parametrize(
    "ttl",
    [
        0,
        -1,
        timedelta(seconds=0),
        timedelta(seconds=-1),
    ],
)
def test_invalid_ttl_raises_value_error(cache, ttl):
    with pytest.raises(ValueError):
        cache._validate_ttl(ttl)


@pytest.mark.parametrize(
    "ttl",
    [
        True,
        False,
        1.5,
        "10",
    ],
)
def test_invalid_ttl_type_raises_type_error(cache, ttl):
    with pytest.raises(TypeError):
        cache._validate_ttl(ttl)


# ---------------------------------------------------------
# Get
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_get_returns_none_when_key_missing(
    cache,
    redis_client,
):
    redis_client.get.return_value = None

    result = await cache.get("users")

    assert result is None

    redis_client.get.assert_awaited_once_with(
        "test:cache:users"
    )


@pytest.mark.asyncio
async def test_get_deserializes_json(
    cache,
    redis_client,
):
    redis_client.get.return_value = '{"name":"Raju","age":26}'

    result = await cache.get("users")

    assert result == {
        "name": "Raju",
        "age": 26,
    }


@pytest.mark.asyncio
async def test_get_supports_list_values(
    cache,
    redis_client,
):
    redis_client.get.return_value = '[1,2,3]'

    result = await cache.get("numbers")

    assert result == [1, 2, 3]


@pytest.mark.asyncio
async def test_get_supports_null_value(
    cache,
    redis_client,
):
    redis_client.get.return_value = "null"

    result = await cache.get("nullable")

    assert result is None


@pytest.mark.asyncio
async def test_get_raises_for_invalid_json(
    cache,
    redis_client,
):
    redis_client.get.return_value = "invalid-json"

    with pytest.raises(json.JSONDecodeError):
        await cache.get("users")


# ---------------------------------------------------------
# Set
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_set_serializes_json(
    cache,
    redis_client,
):
    result = await cache.set(
        "users",
        {"name": "Raju"},
    )

    assert result is True

    redis_client.set.assert_awaited_once_with(
        "test:cache:users",
        '{"name":"Raju"}',
        ex=None,
    )


@pytest.mark.asyncio
async def test_set_with_integer_ttl(
    cache,
    redis_client,
):
    await cache.set(
        "users",
        {"name": "Raju"},
        ttl=300,
    )

    redis_client.set.assert_awaited_once_with(
        "test:cache:users",
        '{"name":"Raju"}',
        ex=300,
    )


@pytest.mark.asyncio
async def test_set_with_timedelta_ttl(
    cache,
    redis_client,
):
    ttl = timedelta(minutes=5)

    await cache.set(
        "users",
        {"name": "Raju"},
        ttl=ttl,
    )

    redis_client.set.assert_awaited_once_with(
        "test:cache:users",
        '{"name":"Raju"}',
        ex=ttl,
    )


@pytest.mark.asyncio
async def test_set_returns_false_when_redis_returns_false(
    cache,
    redis_client,
):
    redis_client.set.return_value = False

    result = await cache.set("users", {"name": "Raju"})

    assert result is False


@pytest.mark.asyncio
async def test_set_rejects_non_json_serializable_value(cache):
    with pytest.raises(TypeError):
        await cache.set(
            "users",
            {"invalid": object()},
        )


@pytest.mark.asyncio
async def test_set_rejects_nan(cache):
    with pytest.raises(ValueError):
        await cache.set(
            "numbers",
            {"value": float("nan")},
        )


@pytest.mark.asyncio
async def test_set_rejects_invalid_ttl(cache):
    with pytest.raises(ValueError):
        await cache.set(
            "users",
            {"name": "Raju"},
            ttl=0,
        )


# ---------------------------------------------------------
# Delete
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_delete_returns_true_when_deleted(
    cache,
    redis_client,
):
    redis_client.delete.return_value = 1

    result = await cache.delete("users")

    assert result is True

    redis_client.delete.assert_awaited_once_with(
        "test:cache:users"
    )


@pytest.mark.asyncio
async def test_delete_returns_false_when_missing(
    cache,
    redis_client,
):
    redis_client.delete.return_value = 0

    result = await cache.delete("users")

    assert result is False


# ---------------------------------------------------------
# Exists
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_exists_returns_true(
    cache,
    redis_client,
):
    redis_client.exists.return_value = 1

    assert await cache.exists("users") is True


@pytest.mark.asyncio
async def test_exists_returns_false(
    cache,
    redis_client,
):
    redis_client.exists.return_value = 0

    assert await cache.exists("users") is False


# ---------------------------------------------------------
# Pattern building
# ---------------------------------------------------------

def test_build_pattern(cache):
    assert cache._build_pattern(
        "http:users:*"
    ) == "test:cache:http:users:*"


def test_build_pattern_strips_leading_colon(cache):
    assert cache._build_pattern(
        ":http:users:*"
    ) == "test:cache:http:users:*"


@pytest.mark.parametrize(
    "pattern",
    [
        "",
        " ",
        None,
    ],
)
def test_invalid_pattern_raises_value_error(cache, pattern):
    with pytest.raises(ValueError):
        cache._build_pattern(pattern)


# ---------------------------------------------------------
# Delete pattern
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_delete_pattern_deletes_matching_keys(
    cache,
    redis_client,
):
    keys = [
        b"test:cache:http:users:1",
        b"test:cache:http:users:2",
    ]

    async def scan_iter(match):
        assert match == "test:cache:http:users:*"

        for key in keys:
            yield key

    redis_client.scan_iter = scan_iter
    redis_client.delete.return_value = 2

    result = await cache.delete_pattern("http:users:*")

    assert result == 2

    redis_client.delete.assert_awaited_once_with(*keys)


@pytest.mark.asyncio
async def test_delete_pattern_returns_zero_when_no_keys(
    cache,
    redis_client,
):
    async def scan_iter(match):
        assert match == "test:cache:http:users:*"
        if False:
            yield None

    redis_client.scan_iter = scan_iter

    result = await cache.delete_pattern("http:users:*")

    assert result == 0

    redis_client.delete.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_pattern_deletes_in_batches(
    cache,
    redis_client,
):
    keys = [
        f"test:cache:key:{index}".encode()
        for index in range(1001)
    ]

    async def scan_iter(match):
        for key in keys:
            yield key

    redis_client.scan_iter = scan_iter
    redis_client.delete.return_value = 500

    result = await cache.delete_pattern("key:*")

    assert result == 1500

    assert redis_client.delete.await_count == 3

    calls = redis_client.delete.await_args_list

    assert len(calls[0].args) == 500
    assert len(calls[1].args) == 500
    assert len(calls[2].args) == 1


# ---------------------------------------------------------
# Clear
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_clear_deletes_all_cache_keys(
    cache,
    redis_client,
):
    async def scan_iter(match):
        assert match == "test:cache:*"

        yield b"test:cache:users"
        yield b"test:cache:posts"

    redis_client.scan_iter = scan_iter
    redis_client.delete.return_value = 2

    result = await cache.clear()

    assert result == 2

    redis_client.delete.assert_awaited_once_with(
        b"test:cache:users",
        b"test:cache:posts",
    )


@pytest.mark.asyncio
async def test_clear_returns_zero_when_empty(
    cache,
    redis_client,
):
    async def scan_iter(match):
        if False:
            yield None

    redis_client.scan_iter = scan_iter

    result = await cache.clear()

    assert result == 0
    redis_client.delete.assert_not_awaited()



@pytest.mark.asyncio
async def test_acquire_lock_returns_token(cache, redis_client):
    redis_client.set.return_value = True

    token = await cache.acquire_lock(
        "users",
        timeout=30,
    )

    assert isinstance(token, str)
    assert len(token) > 20

    redis_client.set.assert_awaited_once_with(
        "test:cache:lock:users",
        token,
        nx=True,
        ex=30,
    )


@pytest.mark.asyncio
async def test_acquire_lock_returns_none_when_already_locked(
    cache,
    redis_client,
):
    redis_client.set.return_value = None

    result = await cache.acquire_lock("users", timeout=30)

    assert result is None


@pytest.mark.asyncio
async def test_acquire_lock_rejects_invalid_timeout(cache):
    with pytest.raises(ValueError):
        await cache.acquire_lock("users", timeout=0)

    with pytest.raises(TypeError):
        await cache.acquire_lock("users", timeout=True)


@pytest.mark.asyncio
async def test_release_lock_uses_atomic_compare_and_delete(
    cache,
    redis_client,
):
    redis_client.eval = AsyncMock(return_value=1)

    result = await cache.release_lock(
        "users",
        "owner-token",
    )

    assert result is True

    args = redis_client.eval.await_args.args

    assert args[1] == 1
    assert args[2] == "test:cache:lock:users"
    assert args[3] == "owner-token"


@pytest.mark.asyncio
async def test_release_lock_returns_false_for_non_owner(
    cache,
    redis_client,
):
    redis_client.eval = AsyncMock(return_value=0)

    result = await cache.release_lock(
        "users",
        "wrong-token",
    )

    assert result is False


@pytest.mark.asyncio
async def test_release_lock_rejects_empty_token(cache):
    with pytest.raises(ValueError):
        await cache.release_lock("users", "")
