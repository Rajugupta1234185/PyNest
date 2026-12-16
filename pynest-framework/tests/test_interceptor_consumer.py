
import pytest

from pynest.core.container import Container
from pynest.core.exceptions import ModuleDefinitionException
from pynest.core.interceptor import Interceptor
from pynest.core.interceptor_consumer import InterceptorConsumer
from pynest.core.module_registry import ModuleRegistry
from pynest.core.resolution_context import ResolutionContext
from pynest.decorators.module import Module


class Dependency:
    def __init__(self):
        self.value = "injected"


class SingletonInterceptor(Interceptor):

    def __init__(self, dependency: Dependency):
        self.dependency = dependency

    async def intercept(self, context, next_handler):
        return await next_handler()


class RequestInterceptor(Interceptor):

    async def intercept(self, context, next_handler):
        return await next_handler()


class TransientInterceptor(Interceptor):

    async def intercept(self, context, next_handler):
        return await next_handler()


class ConsumerModule:
    pass


def create_registry(providers):
    module = type(
        "TestConsumerModule",
        (),
        {},
    )

    module = Module(providers=providers)(module)

    registry = ModuleRegistry(Container())
    registry.register(module)

    return registry, module


@pytest.mark.asyncio
async def test_singleton_interceptor_is_reused():

    registry, module = create_registry([
        SingletonInterceptor,
        Dependency,
    ])

    consumer = InterceptorConsumer(registry)
    context = ResolutionContext()

    first = await registry.resolve_async(
        module,
        SingletonInterceptor,
        context,
    )

    second = await registry.resolve_async(
        module,
        SingletonInterceptor,
        context,
    )

    assert first is second

    await context.close()


@pytest.mark.asyncio
async def test_request_interceptor_is_reused_within_context():

    registry, module = create_registry([
        {
            "provide": RequestInterceptor,
            "use_class": RequestInterceptor,
            "scope": "request",
        },
    ])

    context = ResolutionContext()

    first = await registry.resolve_async(
        module,
        RequestInterceptor,
        context,
    )

    second = await registry.resolve_async(
        module,
        RequestInterceptor,
        context,
    )

    assert first is second

    await context.close()


@pytest.mark.asyncio
async def test_request_interceptor_is_isolated_between_contexts():

    registry, module = create_registry([
        {
            "provide": RequestInterceptor,
            "use_class": RequestInterceptor,
            "scope": "request",
        },
    ])

    first_context = ResolutionContext()
    second_context = ResolutionContext()

    first = await registry.resolve_async(
        module,
        RequestInterceptor,
        first_context,
    )

    second = await registry.resolve_async(
        module,
        RequestInterceptor,
        second_context,
    )

    assert first is not second

    await first_context.close()
    await second_context.close()


@pytest.mark.asyncio
async def test_transient_interceptor_creates_new_instance():

    registry, module = create_registry([
        {
            "provide": TransientInterceptor,
            "use_class": TransientInterceptor,
            "scope": "transient",
        },
    ])

    context = ResolutionContext()

    first = await registry.resolve_async(
        module,
        TransientInterceptor,
        context,
    )

    second = await registry.resolve_async(
        module,
        TransientInterceptor,
        context,
    )

    assert first is not second

    await context.close()


@pytest.mark.asyncio
async def test_interceptor_dependencies_are_injected():

    registry, module = create_registry([
        SingletonInterceptor,
        Dependency,
    ])

    context = ResolutionContext()

    interceptor = await registry.resolve_async(
        module,
        SingletonInterceptor,
        context,
    )

    assert isinstance(interceptor.dependency, Dependency)
    assert interceptor.dependency.value == "injected"

    await context.close()


@pytest.mark.asyncio
async def test_interceptor_chain_executes_in_order():

    execution_log = []

    class FirstInterceptor(Interceptor):

        async def intercept(self, context, next_handler):
            execution_log.append("first_before")

            result = await next_handler()

            execution_log.append("first_after")

            return result

    class SecondInterceptor(Interceptor):

        async def intercept(self, context, next_handler):
            execution_log.append("second_before")

            result = await next_handler()

            execution_log.append("second_after")

            return result

    registry, module = create_registry([
        FirstInterceptor,
        SecondInterceptor,
    ])

    consumer = InterceptorConsumer(registry)
    context = ResolutionContext()

    async def handler():
        execution_log.append("handler")
        return "result"

    result = await consumer.execute(
        module_class=module,
        interceptors=(
            FirstInterceptor,
            SecondInterceptor,
        ),
        context=None,
        resolution_context=context,
        handler=handler,
    )

    assert result == "result"

    assert execution_log == [
        "first_before",
        "second_before",
        "handler",
        "second_after",
        "first_after",
    ]

    await context.close()


@pytest.mark.asyncio
async def test_interceptor_can_short_circuit_handler():

    handler_called = False

    class ShortCircuitInterceptor(Interceptor):

        async def intercept(self, context, next_handler):
            return {
                "blocked": True,
            }

    registry, module = create_registry([
        ShortCircuitInterceptor,
    ])

    consumer = InterceptorConsumer(registry)
    resolution_context = ResolutionContext()

    async def handler():
        nonlocal handler_called
        handler_called = True
        return "handler_result"

    result = await consumer.execute(
        module_class=module,
        interceptors=(ShortCircuitInterceptor,),
        context=None,
        resolution_context=resolution_context,
        handler=handler,
    )

    assert result == {
        "blocked": True,
    }

    assert handler_called is False

    await resolution_context.close()


@pytest.mark.asyncio
async def test_interceptor_exception_propagates():

    class FailingInterceptor(Interceptor):

        async def intercept(self, context, next_handler):
            raise RuntimeError("interceptor failed")

    registry, module = create_registry([
        FailingInterceptor,
    ])

    consumer = InterceptorConsumer(registry)
    resolution_context = ResolutionContext()

    async def handler():
        return "handler_result"

    with pytest.raises(
        RuntimeError,
        match="interceptor failed",
    ):
        await consumer.execute(
            module_class=module,
            interceptors=(FailingInterceptor,),
            context=None,
            resolution_context=resolution_context,
            handler=handler,
        )

    await resolution_context.close()


@pytest.mark.asyncio
async def test_invalid_interceptor_class_is_rejected():

    class NotAnInterceptor:
        pass

    registry, module = create_registry([
        NotAnInterceptor,
    ])

    consumer = InterceptorConsumer(registry)
    resolution_context = ResolutionContext()

    async def handler():
        return "result"

    with pytest.raises(
        ModuleDefinitionException,
        match="must implement Interceptor",
    ):
        await consumer.execute(
            module_class=module,
            interceptors=(NotAnInterceptor,),
            context=None,
            resolution_context=resolution_context,
            handler=handler,
        )

    await resolution_context.close()
