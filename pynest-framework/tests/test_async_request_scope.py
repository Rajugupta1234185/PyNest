
import pytest

from pynest.core.container import Container
from pynest.core.resolution_context import ResolutionContext
from pynest.core.exceptions import DependencyResolutionException


class AsyncRequestService:
    pass


class AsyncUserService:
    pass


class AsyncOrderService:
    def __init__(self, user: AsyncUserService):
        self.user = user


class AsyncNotificationService:
    def __init__(self, user: AsyncUserService):
        self.user = user


@pytest.mark.asyncio
async def test_async_request_provider_requires_context():

    container = Container()

    container.register(
        AsyncRequestService,
        scope="request",
    )

    with pytest.raises(DependencyResolutionException):
        await container.resolve_async(AsyncRequestService)


@pytest.mark.asyncio
async def test_async_request_scope_same_context():

    container = Container()

    container.register(
        AsyncRequestService,
        scope="request",
    )

    context = ResolutionContext()

    first = await container.resolve_async(
        AsyncRequestService,
        context,
    )

    second = await container.resolve_async(
        AsyncRequestService,
        context,
    )

    assert first is second


@pytest.mark.asyncio
async def test_async_request_scope_different_contexts():

    container = Container()

    container.register(
        AsyncRequestService,
        scope="request",
    )

    first_context = ResolutionContext()
    second_context = ResolutionContext()

    first = await container.resolve_async(
        AsyncRequestService,
        first_context,
    )

    second = await container.resolve_async(
        AsyncRequestService,
        second_context,
    )

    assert first is not second


@pytest.mark.asyncio
async def test_async_request_dependencies_share_context():

    container = Container()

    container.register(AsyncUserService, scope="request")
    container.register(AsyncOrderService, scope="request")
    container.register(AsyncNotificationService, scope="request")

    context = ResolutionContext()

    order = await container.resolve_async(
        AsyncOrderService,
        context,
    )

    notification = await container.resolve_async(
        AsyncNotificationService,
        context,
    )

    assert order.user is notification.user


@pytest.mark.asyncio
async def test_async_singleton_shared_between_contexts():

    container = Container()

    container.register(AsyncRequestService, scope="singleton")

    first = await container.resolve_async(
        AsyncRequestService,
        ResolutionContext(),
    )

    second = await container.resolve_async(
        AsyncRequestService,
        ResolutionContext(),
    )

    assert first is second
