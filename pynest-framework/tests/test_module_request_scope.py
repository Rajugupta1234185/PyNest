
import pytest

from pynest.core.container import Container
from pynest.core.module_registry import ModuleRegistry
from pynest.core.resolution_context import ResolutionContext
from pynest.decorators.module import Module
from pynest.decorators.injectable import Injectable


@Injectable(scope="request")
class UserService:
    pass


@Injectable(scope="request")
class OrderService:
    def __init__(self, user: UserService):
        self.user = user


@Injectable(scope="request")
class NotificationService:
    def __init__(self, user: UserService):
        self.user = user


@Module(
    providers=[UserService],
    exports=[UserService],
)
class UserModule:
    pass


@Module(
    imports=[UserModule],
    providers=[OrderService],
)
class OrderModule:
    pass


@Module(
    imports=[UserModule],
    providers=[NotificationService],
)
class NotificationModule:
    pass


@pytest.mark.asyncio
async def test_async_request_scope_shared_across_modules():

    container = Container()
    registry = ModuleRegistry(container)

    registry.register(OrderModule)
    registry.register(NotificationModule)

    context = ResolutionContext()

    order = await registry.resolve_async(
        OrderModule,
        OrderService,
        context,
    )

    notification = await registry.resolve_async(
        NotificationModule,
        NotificationService,
        context,
    )

    # Both modules should share UserService
    # because they use the same request context.
    assert order.user is notification.user


@pytest.mark.asyncio
async def test_async_request_scope_isolated_between_contexts():

    container = Container()
    registry = ModuleRegistry(container)

    registry.register(OrderModule)

    first_context = ResolutionContext()
    second_context = ResolutionContext()

    first = await registry.resolve_async(
        OrderModule,
        OrderService,
        first_context,
    )

    second = await registry.resolve_async(
        OrderModule,
        OrderService,
        second_context,
    )

    # Different contexts should create different instances.
    assert first is not second
    assert first.user is not second.user


@pytest.mark.asyncio
async def test_async_request_scope_reuses_instance_within_context():

    container = Container()
    registry = ModuleRegistry(container)

    registry.register(OrderModule)

    context = ResolutionContext()

    first = await registry.resolve_async(
        OrderModule,
        OrderService,
        context,
    )

    second = await registry.resolve_async(
        OrderModule,
        OrderService,
        context,
    )

    assert first is second
    assert first.user is second.user
