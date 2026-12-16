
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


class TestGateway:
    pass


async def sample_handler():
    pass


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

    return manager, registry


def make_definition():
    return {
        "module": TestGateway,
        "class": TestGateway,
        "path": "/test",
        "handlers": {},
    }


def make_execution_context(exception=None):
    return SimpleNamespace(
        exception=exception,
        get_class=lambda: TestGateway,
        get_handler=lambda: sample_handler,
    )


def attach_filters(target, *filters):
    target.__pynest_filters__ = tuple(filters)


def attach_catch(target, *exception_types):
    target.__pynest_catch_exceptions__ = tuple(
        exception_types
    )


# --------------------------------------------------
# Test filters
# --------------------------------------------------


class HandlerFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "event": "handler_error",
            "data": {
                "message": "Handled by handler filter",
            },
        }


attach_catch(HandlerFilter, ValueError)


class GatewayFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "event": "gateway_error",
            "data": {
                "message": "Handled by gateway filter",
            },
        }


attach_catch(GatewayFilter, ValueError)


class GlobalFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "event": "global_error",
            "data": {
                "message": "Handled by global filter",
            },
        }


attach_catch(GlobalFilter, ValueError)


class NonMatchingFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "event": "wrong_error",
            "data": {},
        }


attach_catch(NonMatchingFilter, TypeError)


class SyncFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "message": "Synchronous filter",
        }


attach_catch(SyncFilter, ValueError)


class AsyncFilter(ExceptionFilter):

    async def catch(self, exception, context):
        return {
            "message": "Asynchronous filter",
        }


attach_catch(AsyncFilter, ValueError)


class CatchAllFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "message": "Caught all exceptions",
        }


# --------------------------------------------------
# Handler-level filter
# --------------------------------------------------


@pytest.mark.asyncio
async def test_handler_level_filter_handles_exception():

    manager, registry = make_manager(
        instances={
            HandlerFilter: HandlerFilter(),
        }
    )

    attach_filters(sample_handler, HandlerFilter)

    websocket = FakeWebSocket()
    resolution_context = FakeResolutionContext()
    definition = make_definition()

    await manager._handle_handler_exception(
        definition=definition,
        handler_definition=sample_handler,
        exception=ValueError("Invalid message"),
        execution_context=make_execution_context(),
        connection_context=resolution_context,
        websocket=websocket,
    )

    websocket.send_json.assert_awaited_once_with(
        {
            "event": "handler_error",
            "data": {
                "message": "Handled by handler filter",
            },
        }
    )

    assert registry.instantiate_calls[0][1] is HandlerFilter


# --------------------------------------------------
# Gateway-level filter
# --------------------------------------------------


@pytest.mark.asyncio
async def test_gateway_level_filter_handles_exception():

    manager, registry = make_manager(
        instances={
            GatewayFilter: GatewayFilter(),
            NonMatchingFilter: NonMatchingFilter(),
        }
    )

    attach_filters(
        sample_handler,
        NonMatchingFilter,
    )

    attach_filters(
        TestGateway,
        GatewayFilter,
    )

    websocket = FakeWebSocket()
    resolution_context = FakeResolutionContext()

    await manager._handle_handler_exception(
        definition=make_definition(),
        handler_definition=sample_handler,
        exception=ValueError("Gateway error"),
        execution_context=make_execution_context(),
        connection_context=resolution_context,
        websocket=websocket,
    )

    websocket.send_json.assert_awaited_once_with(
        {
            "event": "gateway_error",
            "data": {
                "message": "Handled by gateway filter",
            },
        }
    )


# --------------------------------------------------
# Global filter
# --------------------------------------------------


@pytest.mark.asyncio
async def test_global_filter_handles_exception():

    manager, registry = make_manager(
        instances={
            GlobalFilter: GlobalFilter(),
            NonMatchingFilter: NonMatchingFilter(),
        },
        global_filters=(GlobalFilter,),
    )

    attach_filters(
        sample_handler,
        NonMatchingFilter,
    )

    attach_filters(
        TestGateway,
        NonMatchingFilter,
    )

    websocket = FakeWebSocket()
    resolution_context = FakeResolutionContext()

    await manager._handle_handler_exception(
        definition=make_definition(),
        handler_definition=sample_handler,
        exception=ValueError("Global error"),
        execution_context=make_execution_context(),
        connection_context=resolution_context,
        websocket=websocket,
    )

    websocket.send_json.assert_awaited_once_with(
        {
            "event": "global_error",
            "data": {
                "message": "Handled by global filter",
            },
        }
    )


# --------------------------------------------------
# Filter precedence
# --------------------------------------------------


@pytest.mark.asyncio
async def test_handler_filter_has_priority_over_gateway_and_global():

    manager, registry = make_manager(
        instances={
            HandlerFilter: HandlerFilter(),
            GatewayFilter: GatewayFilter(),
            GlobalFilter: GlobalFilter(),
        },
        global_filters=(GlobalFilter,),
    )

    attach_filters(
        sample_handler,
        HandlerFilter,
    )

    attach_filters(
        TestGateway,
        GatewayFilter,
    )

    websocket = FakeWebSocket()

    await manager._handle_handler_exception(
        definition=make_definition(),
        handler_definition=sample_handler,
        exception=ValueError("Priority test"),
        execution_context=make_execution_context(),
        connection_context=FakeResolutionContext(),
        websocket=websocket,
    )

    assert len(registry.instantiate_calls) == 1

    assert registry.instantiate_calls[0][1] is HandlerFilter

    websocket.send_json.assert_awaited_once_with(
        {
            "event": "handler_error",
            "data": {
                "message": "Handled by handler filter",
            },
        }
    )


# --------------------------------------------------
# Exception matching
# --------------------------------------------------


@pytest.mark.asyncio
async def test_non_matching_filter_is_skipped():

    manager, registry = make_manager(
        instances={
            NonMatchingFilter: NonMatchingFilter(),
            HandlerFilter: HandlerFilter(),
        }
    )

    attach_filters(
        sample_handler,
        NonMatchingFilter,
        HandlerFilter,
    )

    websocket = FakeWebSocket()

    await manager._handle_handler_exception(
        definition=make_definition(),
        handler_definition=sample_handler,
        exception=ValueError("Matching test"),
        execution_context=make_execution_context(),
        connection_context=FakeResolutionContext(),
        websocket=websocket,
    )

    assert len(registry.instantiate_calls) == 1

    assert registry.instantiate_calls[0][1] is HandlerFilter

    websocket.send_json.assert_awaited_once()


# --------------------------------------------------
# Synchronous filter
# --------------------------------------------------


@pytest.mark.asyncio
async def test_synchronous_exception_filter():

    manager, registry = make_manager(
        instances={
            SyncFilter: SyncFilter(),
        }
    )

    attach_filters(
        sample_handler,
        SyncFilter,
    )

    websocket = FakeWebSocket()

    await manager._handle_handler_exception(
        definition=make_definition(),
        handler_definition=sample_handler,
        exception=ValueError("Sync test"),
        execution_context=make_execution_context(),
        connection_context=FakeResolutionContext(),
        websocket=websocket,
    )

    websocket.send_json.assert_awaited_once_with(
        {
            "event": "error",
            "data": {
                "message": "Synchronous filter",
            },
        }
    )


# --------------------------------------------------
# Asynchronous filter
# --------------------------------------------------


@pytest.mark.asyncio
async def test_asynchronous_exception_filter():

    manager, registry = make_manager(
        instances={
            AsyncFilter: AsyncFilter(),
        }
    )

    attach_filters(
        sample_handler,
        AsyncFilter,
    )

    websocket = FakeWebSocket()

    await manager._handle_handler_exception(
        definition=make_definition(),
        handler_definition=sample_handler,
        exception=ValueError("Async test"),
        execution_context=make_execution_context(),
        connection_context=FakeResolutionContext(),
        websocket=websocket,
    )

    websocket.send_json.assert_awaited_once_with(
        {
            "event": "error",
            "data": {
                "message": "Asynchronous filter",
            },
        }
    )


# --------------------------------------------------
# Dependency injection and lifecycle
# --------------------------------------------------


@pytest.mark.asyncio
async def test_exception_filter_uses_module_registry_and_connection_context():

    instance = HandlerFilter()

    manager, registry = make_manager(
        instances={
            HandlerFilter: instance,
        }
    )

    attach_filters(
        sample_handler,
        HandlerFilter,
    )

    websocket = FakeWebSocket()
    resolution_context = FakeResolutionContext()

    await manager._handle_handler_exception(
        definition=make_definition(),
        handler_definition=sample_handler,
        exception=ValueError("DI test"),
        execution_context=make_execution_context(),
        connection_context=resolution_context,
        websocket=websocket,
    )

    assert registry.instantiate_calls == [
        (
            TestGateway,
            HandlerFilter,
            resolution_context,
        )
    ]

    resolution_context.set.assert_called_once_with(
        HandlerFilter,
        instance,
    )

    resolution_context.initialize_instance.assert_awaited_once_with(
        instance
    )


# --------------------------------------------------
# Unhandled exception
# --------------------------------------------------


@pytest.mark.asyncio
async def test_unhandled_exception_sends_default_error():

    manager, registry = make_manager()

    attach_filters(
        sample_handler,
        NonMatchingFilter,
    )

    registry.instances[NonMatchingFilter] = NonMatchingFilter()

    websocket = FakeWebSocket()

    await manager._handle_handler_exception(
        definition=make_definition(),
        handler_definition=sample_handler,
        exception=ValueError("Unhandled"),
        execution_context=make_execution_context(),
        connection_context=FakeResolutionContext(),
        websocket=websocket,
    )

    websocket.send_json.assert_awaited_once_with(
        {
            "event": "error",
            "data": {
                "message": (
                    "An error occurred while handling the event."
                ),
            },
        }
    )


# --------------------------------------------------
# Connection continuity
# --------------------------------------------------


@pytest.mark.asyncio
async def test_handled_exception_does_not_close_websocket():

    manager, registry = make_manager(
        instances={
            HandlerFilter: HandlerFilter(),
        }
    )

    attach_filters(
        sample_handler,
        HandlerFilter,
    )

    websocket = FakeWebSocket()

    await manager._handle_handler_exception(
        definition=make_definition(),
        handler_definition=sample_handler,
        exception=ValueError("Connection continuity"),
        execution_context=make_execution_context(),
        connection_context=FakeResolutionContext(),
        websocket=websocket,
    )

    websocket.close.assert_not_awaited()

    websocket.send_json.assert_awaited_once()
