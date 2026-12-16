
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from pynest.core.exception_filter import ExceptionFilter
from pynest.core.exception_filter_consumer import ExceptionFilterConsumer
from pynest.core.websocket import WebSocketGatewayManager


# --------------------------------------------------
# Test infrastructure
# --------------------------------------------------


class FakeModuleRegistry:

    def __init__(self, instances=None):
        self.instances = instances or {}
        self.instantiate_calls = []

    async def instantiate_async(
        self,
        module_class,
        provider_class,
        context=None,
    ):
        self.instantiate_calls.append(
            (module_class, provider_class, context)
        )

        if provider_class not in self.instances:
            raise RuntimeError(
                f"No fake instance registered for "
                f"{provider_class.__name__}"
            )

        return self.instances[provider_class]


class FakeResolutionContext:

    def __init__(self):
        self.set = Mock()
        self.initialize_instance = AsyncMock()


class FakeWebSocket:

    def __init__(self):
        self.send_json = AsyncMock()
        self.close = AsyncMock()


class LifecycleGateway:

    async def handle_connection(self, websocket):
        pass

    async def handle_disconnect(self, websocket):
        pass


# --------------------------------------------------
# Exception filters
# --------------------------------------------------


class ConnectionFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "event": "connection_error",
            "data": {
                "message": "Connection hook handled",
            },
        }


class DisconnectFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "event": "disconnect_error",
            "data": {
                "message": "Disconnect hook handled",
            },
        }


class GlobalFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "event": "global_error",
            "data": {
                "message": "Global filter handled",
            },
        }


class NonMatchingFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "message": "Should not execute",
        }


ConnectionFilter.__pynest_catch_exceptions__ = (ValueError,)
DisconnectFilter.__pynest_catch_exceptions__ = (ValueError,)
GlobalFilter.__pynest_catch_exceptions__ = (ValueError,)
NonMatchingFilter.__pynest_catch_exceptions__ = (TypeError,)


# --------------------------------------------------
# Helpers
# --------------------------------------------------


def attach_filters(target, *filters):
    target.__pynest_filters__ = tuple(filters)


def make_manager(
    instances=None,
    global_filters=(),
):
    registry = FakeModuleRegistry(instances)

    manager = WebSocketGatewayManager.__new__(
        WebSocketGatewayManager
    )

    manager.app = SimpleNamespace(
        state=SimpleNamespace(
            global_exception_filters=global_filters,
        )
    )

    manager.module_registry = registry

    manager.exception_filter_consumer = ExceptionFilterConsumer(
        registry
    )

    manager._instances = {
        LifecycleGateway: LifecycleGateway(),
    }

    return manager, registry


def make_definition():
    return {
        "module": LifecycleGateway,
        "class": LifecycleGateway,
        "path": "/lifecycle",
        "handlers": {},
    }


# --------------------------------------------------
# Isolate decorator metadata between tests
# --------------------------------------------------


@pytest.fixture(autouse=True)
def clear_filter_metadata():

    targets = (
        LifecycleGateway,
        LifecycleGateway.handle_connection,
        LifecycleGateway.handle_disconnect,
    )

    for target in targets:
        if hasattr(target, "__pynest_filters__"):
            delattr(target, "__pynest_filters__")

    yield

    for target in targets:
        if hasattr(target, "__pynest_filters__"):
            delattr(target, "__pynest_filters__")


# --------------------------------------------------
# Connection lifecycle filter
# --------------------------------------------------


@pytest.mark.asyncio
async def test_connection_lifecycle_filter_handles_exception():

    manager, registry = make_manager(
        instances={
            ConnectionFilter: ConnectionFilter(),
        }
    )

    attach_filters(
        LifecycleGateway.handle_connection,
        ConnectionFilter,
    )

    websocket = FakeWebSocket()
    resolution_context = FakeResolutionContext()

    handled = await manager._handle_lifecycle_exception(
        definition=make_definition(),
        hook_name="handle_connection",
        exception=ValueError("Connection failed"),
        websocket=websocket,
        connection_context=resolution_context,
        send_response=True,
    )

    assert handled is True

    websocket.send_json.assert_awaited_once_with(
        {
            "event": "connection_error",
            "data": {
                "message": "Connection hook handled",
            },
        }
    )


# --------------------------------------------------
# Disconnect lifecycle filter
# --------------------------------------------------


@pytest.mark.asyncio
async def test_disconnect_lifecycle_filter_does_not_send_response():

    manager, registry = make_manager(
        instances={
            DisconnectFilter: DisconnectFilter(),
        }
    )

    attach_filters(
        LifecycleGateway.handle_disconnect,
        DisconnectFilter,
    )

    websocket = FakeWebSocket()
    resolution_context = FakeResolutionContext()

    handled = await manager._handle_lifecycle_exception(
        definition=make_definition(),
        hook_name="handle_disconnect",
        exception=ValueError("Disconnect failed"),
        websocket=websocket,
        connection_context=resolution_context,
        send_response=False,
    )

    assert handled is True

    websocket.send_json.assert_not_awaited()


# --------------------------------------------------
# Gateway filter priority
# --------------------------------------------------


@pytest.mark.asyncio
async def test_gateway_filter_has_priority_over_global_filter():

    manager, registry = make_manager(
        instances={
            ConnectionFilter: ConnectionFilter(),
            GlobalFilter: GlobalFilter(),
        },
        global_filters=(GlobalFilter,),
    )

    attach_filters(
        LifecycleGateway.handle_connection,
        ConnectionFilter,
    )

    websocket = FakeWebSocket()

    handled = await manager._handle_lifecycle_exception(
        definition=make_definition(),
        hook_name="handle_connection",
        exception=ValueError("Priority test"),
        websocket=websocket,
        connection_context=FakeResolutionContext(),
        send_response=True,
    )

    assert handled is True

    assert len(registry.instantiate_calls) == 1

    assert registry.instantiate_calls[0][1] is ConnectionFilter

    websocket.send_json.assert_awaited_once_with(
        {
            "event": "connection_error",
            "data": {
                "message": "Connection hook handled",
            },
        }
    )


# --------------------------------------------------
# Global filter
# --------------------------------------------------


@pytest.mark.asyncio
async def test_global_filter_handles_lifecycle_exception():

    manager, registry = make_manager(
        instances={
            GlobalFilter: GlobalFilter(),
        },
        global_filters=(GlobalFilter,),
    )

    websocket = FakeWebSocket()

    handled = await manager._handle_lifecycle_exception(
        definition=make_definition(),
        hook_name="handle_connection",
        exception=ValueError("Global lifecycle error"),
        websocket=websocket,
        connection_context=FakeResolutionContext(),
        send_response=True,
    )

    assert handled is True

    assert len(registry.instantiate_calls) == 1

    assert registry.instantiate_calls[0][1] is GlobalFilter

    websocket.send_json.assert_awaited_once_with(
        {
            "event": "global_error",
            "data": {
                "message": "Global filter handled",
            },
        }
    )


# --------------------------------------------------
# Exception type matching
# --------------------------------------------------


@pytest.mark.asyncio
async def test_non_matching_lifecycle_filter_is_skipped():

    manager, registry = make_manager(
        instances={
            NonMatchingFilter: NonMatchingFilter(),
            ConnectionFilter: ConnectionFilter(),
        }
    )

    attach_filters(
        LifecycleGateway.handle_connection,
        NonMatchingFilter,
        ConnectionFilter,
    )

    websocket = FakeWebSocket()

    handled = await manager._handle_lifecycle_exception(
        definition=make_definition(),
        hook_name="handle_connection",
        exception=ValueError("Matching test"),
        websocket=websocket,
        connection_context=FakeResolutionContext(),
        send_response=True,
    )

    assert handled is True

    assert len(registry.instantiate_calls) == 1

    assert registry.instantiate_calls[0][1] is ConnectionFilter

    websocket.send_json.assert_awaited_once_with(
        {
            "event": "connection_error",
            "data": {
                "message": "Connection hook handled",
            },
        }
    )


# --------------------------------------------------
# Unhandled lifecycle exception
# --------------------------------------------------


@pytest.mark.asyncio
async def test_unhandled_lifecycle_exception_returns_false():

    manager, registry = make_manager()

    websocket = FakeWebSocket()

    handled = await manager._handle_lifecycle_exception(
        definition=make_definition(),
        hook_name="handle_connection",
        exception=ValueError("Unhandled"),
        websocket=websocket,
        connection_context=FakeResolutionContext(),
        send_response=True,
    )

    assert handled is False

    websocket.send_json.assert_not_awaited()


# --------------------------------------------------
# Dependency injection and connection context
# --------------------------------------------------


@pytest.mark.asyncio
async def test_lifecycle_filter_uses_connection_resolution_context():

    instance = ConnectionFilter()

    manager, registry = make_manager(
        instances={
            ConnectionFilter: instance,
        }
    )

    attach_filters(
        LifecycleGateway.handle_connection,
        ConnectionFilter,
    )

    websocket = FakeWebSocket()
    resolution_context = FakeResolutionContext()

    await manager._handle_lifecycle_exception(
        definition=make_definition(),
        hook_name="handle_connection",
        exception=ValueError("DI test"),
        websocket=websocket,
        connection_context=resolution_context,
        send_response=True,
    )

    assert registry.instantiate_calls == [
        (
            LifecycleGateway,
            ConnectionFilter,
            resolution_context,
        )
    ]

    resolution_context.set.assert_called_once_with(
        ConnectionFilter,
        instance,
    )

    resolution_context.initialize_instance.assert_awaited_once_with(
        instance
    )
