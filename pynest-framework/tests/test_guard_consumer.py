
import pytest

from pynest.core.guard_consumer import GuardConsumer
from pynest.core.guards import CanActivate


class FakeModuleRegistry:

    def __init__(self):
        self.instances = []

    async def instantiate_async(
        self,
        module_class,
        implementation,
        context=None,
    ):
        instance = implementation()
        self.instances.append(instance)
        return instance


class AllowGuard(CanActivate):

    def can_activate(self, context):
        return True


class DenyGuard(CanActivate):

    def can_activate(self, context):
        return False


class AsyncAllowGuard(CanActivate):

    async def can_activate(self, context):
        return True


class AsyncDenyGuard(CanActivate):

    async def can_activate(self, context):
        return False


class InvalidResultGuard(CanActivate):

    def can_activate(self, context):
        return "yes"


class AppModule:
    pass


@pytest.fixture
def registry():
    return FakeModuleRegistry()


@pytest.fixture
def consumer(registry):
    return GuardConsumer(registry)


@pytest.mark.asyncio
async def test_single_guard_allows_request(consumer):

    result = await consumer.can_activate(
        AppModule,
        (AllowGuard,),
        None,
    )

    assert result is True


@pytest.mark.asyncio
async def test_guard_denies_request(consumer):

    result = await consumer.can_activate(
        AppModule,
        (DenyGuard,),
        None,
    )

    assert result is False


@pytest.mark.asyncio
async def test_async_guard_is_supported(consumer):

    result = await consumer.can_activate(
        AppModule,
        (AsyncAllowGuard,),
        None,
    )

    assert result is True


@pytest.mark.asyncio
async def test_async_guard_can_deny_request(consumer):

    result = await consumer.can_activate(
        AppModule,
        (AsyncDenyGuard,),
        None,
    )

    assert result is False


@pytest.mark.asyncio
async def test_guards_execute_in_order(consumer, registry):

    result = await consumer.can_activate(
        AppModule,
        (AllowGuard, DenyGuard, AsyncAllowGuard),
        None,
    )

    assert result is False

    # Third guard must not execute.
    assert len(registry.instances) == 2


@pytest.mark.asyncio
async def test_empty_guard_list_allows_request(consumer):

    result = await consumer.can_activate(
        AppModule,
        (),
        None,
    )

    assert result is True


@pytest.mark.asyncio
async def test_invalid_guard_class_is_rejected(consumer):

    class InvalidGuard:
        pass

    from pynest.core.exceptions import ModuleDefinitionException

    with pytest.raises(ModuleDefinitionException):
        await consumer.can_activate(
            AppModule,
            (InvalidGuard,),
            None,
        )


@pytest.mark.asyncio
async def test_guard_must_return_boolean(consumer):

    from pynest.core.exceptions import ModuleDefinitionException

    with pytest.raises(ModuleDefinitionException):
        await consumer.can_activate(
            AppModule,
            (InvalidResultGuard,),
            None,
        )
