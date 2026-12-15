
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from starlette.responses import JSONResponse

from pynest.core.execution_context import ExecutionContext
from pynest.decorators.cache_ttl import CacheTTL
from pynest.interceptors.cache_interceptor import CacheInterceptor


class FakeRequest:

    def __init__(
        self,
        method="GET",
        path="/users",
        query=None,
        headers=None,
    ):
        self.method = method
        self.url = SimpleNamespace(path=path)

        self.query_params = SimpleNamespace(
            multi_items=lambda: list((query or {}).items())
        )

        self.headers = headers or {}


class FakeCacheService:

    def __init__(self):
        self.storage = {}
        self.get_calls = []
        self.set_calls = []

    async def get(self, key):
        self.get_calls.append(key)
        return self.storage.get(key)

    async def set(self, key, value, ttl=None):
        self.set_calls.append((key, value, ttl))
        self.storage[key] = value
        return True


class UsersController:

    @CacheTTL(300)
    async def get_users(self):
        pass


_UNSET = object()


def create_context(
    request=None,
    handler=None,
    controller=UsersController,
    ttl=_UNSET,
):
    handler = handler or UsersController.get_users

    if ttl is not _UNSET:
        metadata = dict(
            getattr(handler, "__pynest_metadata__", {})
        )

        if ttl is None:
            metadata.pop("cache_ttl", None)
        else:
            metadata["cache_ttl"] = ttl

        handler.__pynest_metadata__ = metadata

    return ExecutionContext(
        controller_class=controller,
        handler=handler,
        request=request or FakeRequest(),
    )


@pytest.fixture
def cache_service():
    return FakeCacheService()


@pytest.fixture
def interceptor(cache_service):
    return CacheInterceptor(cache_service)


@pytest.mark.asyncio
async def test_cache_miss_executes_handler_and_stores_result(
    interceptor,
    cache_service,
):
    context = create_context()
    handler = AsyncMock(
        return_value={"users": [{"id": 1}]}
    )

    result = await interceptor.intercept(
        context,
        handler,
    )

    assert result == {"users": [{"id": 1}]}
    handler.assert_awaited_once()

    assert len(cache_service.get_calls) == 1
    assert len(cache_service.set_calls) == 1

    _, stored_value, ttl = cache_service.set_calls[0]

    assert stored_value == {
        "_pynest_cache_entry": True,
        "value": {"users": [{"id": 1}]},
    }
    assert ttl == 300


@pytest.mark.asyncio
async def test_cache_hit_skips_handler(
    interceptor,
    cache_service,
):
    context = create_context()

    cache_key = interceptor._build_cache_key(
        context,
        context.switch_to_http().get_request(),
    )

    cache_service.storage[cache_key] = {
        "_pynest_cache_entry": True,
        "value": {"users": [{"id": 1}]},
    }

    handler = AsyncMock()

    result = await interceptor.intercept(
        context,
        handler,
    )

    assert result == {"users": [{"id": 1}]}
    handler.assert_not_awaited()

    assert cache_service.set_calls == []


@pytest.mark.asyncio
async def test_cached_none_is_distinguished_from_cache_miss(
    interceptor,
    cache_service,
):
    context = create_context()

    cache_key = interceptor._build_cache_key(
        context,
        context.switch_to_http().get_request(),
    )

    cache_service.storage[cache_key] = {
        "_pynest_cache_entry": True,
        "value": None,
    }

    handler = AsyncMock(return_value={"unexpected": True})

    result = await interceptor.intercept(
        context,
        handler,
    )

    assert result is None
    handler.assert_not_awaited()


@pytest.mark.asyncio
async def test_post_request_bypasses_cache(
    interceptor,
    cache_service,
):
    context = create_context(
        request=FakeRequest(method="POST")
    )

    handler = AsyncMock(return_value={"created": True})

    result = await interceptor.intercept(context, handler)

    assert result == {"created": True}
    handler.assert_awaited_once()
    assert cache_service.get_calls == []
    assert cache_service.set_calls == []


@pytest.mark.asyncio
async def test_route_without_cache_ttl_bypasses_cache(
    interceptor,
    cache_service,
):
    context = create_context(ttl=None)
    handler = AsyncMock(return_value={"users": []})

    result = await interceptor.intercept(context, handler)

    assert result == {"users": []}
    handler.assert_awaited_once()
    assert cache_service.get_calls == []
    assert cache_service.set_calls == []


@pytest.mark.asyncio
async def test_query_parameters_produce_different_cache_keys(
    interceptor,
):
    context_one = create_context(
        request=FakeRequest(
            query={"page": "1"}
        )
    )

    context_two = create_context(
        request=FakeRequest(
            query={"page": "2"}
        )
    )

    request_one = context_one.switch_to_http().get_request()
    request_two = context_two.switch_to_http().get_request()

    key_one = interceptor._build_cache_key(
        context_one,
        request_one,
    )

    key_two = interceptor._build_cache_key(
        context_two,
        request_two,
    )

    assert key_one != key_two


@pytest.mark.asyncio
async def test_authorization_headers_produce_different_cache_keys(
    interceptor,
):
    context_one = create_context(
        request=FakeRequest(
            headers={"authorization": "Bearer user-one"}
        )
    )

    context_two = create_context(
        request=FakeRequest(
            headers={"authorization": "Bearer user-two"}
        )
    )

    key_one = interceptor._build_cache_key(
        context_one,
        context_one.switch_to_http().get_request(),
    )

    key_two = interceptor._build_cache_key(
        context_two,
        context_two.switch_to_http().get_request(),
    )

    assert key_one != key_two


@pytest.mark.asyncio
async def test_handler_exception_is_not_cached(
    interceptor,
    cache_service,
):
    context = create_context()

    async def failing_handler():
        raise RuntimeError("Handler failed")

    with pytest.raises(RuntimeError, match="Handler failed"):
        await interceptor.intercept(
            context,
            failing_handler,
        )

    assert cache_service.set_calls == []


@pytest.mark.asyncio
async def test_response_object_is_not_cached(
    interceptor,
    cache_service,
):
    context = create_context()

    response = JSONResponse(
        {"message": "success"},
        status_code=201,
    )

    handler = AsyncMock(return_value=response)

    result = await interceptor.intercept(
        context,
        handler,
    )

    assert result is response
    assert cache_service.set_calls == []


@pytest.mark.asyncio
async def test_cache_read_failure_does_not_break_request(
    cache_service,
):
    async def failing_get(key):
        raise ConnectionError("Redis unavailable")

    cache_service.get = failing_get

    interceptor = CacheInterceptor(cache_service)
    context = create_context()

    handler = AsyncMock(return_value={"message": "success"})

    result = await interceptor.intercept(context, handler)

    assert result == {"message": "success"}
    handler.assert_awaited_once()


@pytest.mark.asyncio
async def test_cache_write_failure_does_not_break_request(
    cache_service,
):
    async def failing_set(key, value, ttl=None):
        raise ConnectionError("Redis unavailable")

    cache_service.set = failing_set

    interceptor = CacheInterceptor(cache_service)
    context = create_context()

    handler = AsyncMock(return_value={"message": "success"})

    result = await interceptor.intercept(context, handler)

    assert result == {"message": "success"}
    handler.assert_awaited_once()


def test_cache_ttl_accepts_integer():
    @CacheTTL(60)
    def handler():
        pass

    assert handler.__pynest_metadata__["cache_ttl"] == 60


def test_cache_ttl_accepts_timedelta():
    ttl = timedelta(minutes=5)

    @CacheTTL(ttl)
    def handler():
        pass

    assert handler.__pynest_metadata__["cache_ttl"] == ttl


@pytest.mark.parametrize(
    "ttl",
    [
        0,
        -1,
        True,
        1.5,
        "300",
        None,
        timedelta(seconds=0),
        timedelta(seconds=-1),
    ],
)
def test_cache_ttl_rejects_invalid_values(ttl):

    with pytest.raises((TypeError, ValueError)):
        CacheTTL(ttl)
