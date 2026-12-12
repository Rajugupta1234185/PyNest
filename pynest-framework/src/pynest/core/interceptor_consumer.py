
import inspect

from pynest.core.interceptor import Interceptor
from pynest.core.exceptions import ModuleDefinitionException


class InterceptorConsumer:

    def __init__(self, module_registry):
        self.module_registry = module_registry

    async def execute(
        self,
        module_class: type,
        interceptors: tuple[type, ...],
        context,
        resolution_context,
        handler,
    ):

        async def call_handler():
            result = handler()

            if inspect.isawaitable(result):
                result = await result

            return result

        async def call_interceptor(index):

            if index >= len(interceptors):
                return await call_handler()

            interceptor_class = interceptors[index]

            if not inspect.isclass(interceptor_class):
                raise ModuleDefinitionException(
                    "Interceptor must be a class."
                )

            if not issubclass(interceptor_class, Interceptor):
                raise ModuleDefinitionException(
                    f"{interceptor_class.__name__} must implement Interceptor."
                )

            interceptor = (
                await self.module_registry.instantiate_async(
                    module_class,
                    interceptor_class,
                    resolution_context,
                )
            )

            resolution_context.set(
                interceptor_class,
                interceptor,
            )

            await resolution_context.initialize_instance(
                interceptor
            )

            async def next_handler():
                return await call_interceptor(index + 1)

            result = interceptor.intercept(
                context,
                next_handler,
            )

            if inspect.isawaitable(result):
                result = await result

            return result

        return await call_interceptor(0)
