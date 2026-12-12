import inspect

from pynest.core.middleware import Middleware
from pynest.core.exceptions import ModuleDefinitionException


class MiddlewareConsumer:

    def __init__(self, module_registry):
        self.module_registry = module_registry

    async def execute(
        self,
        module_class: type,
        middlewares: tuple[type, ...],
        request,
        call_next,
        resolution_context,
    ):

        instances = []

        # Resolve and initialize middleware instances.
        for middleware_class in middlewares:

            if not inspect.isclass(middleware_class):
                raise ModuleDefinitionException(
                    "Middleware must be a class."
                )

            if not issubclass(middleware_class, Middleware):
                raise ModuleDefinitionException(
                    f"{middleware_class.__name__} must implement Middleware."
                )

            middleware = await self.module_registry.instantiate_async(
                module_class,
                middleware_class,
                resolution_context,
            )

            resolution_context.set(
                middleware_class,
                middleware,
            )

            await resolution_context.initialize_instance(middleware)

            instances.append(middleware)

        # Build the middleware execution chain.
        async def dispatch(index, current_request):

            if index >= len(instances):
                result = call_next(current_request)

                if inspect.isawaitable(result):
                    result = await result

                return result

            middleware = instances[index]

            async def next_handler(next_request):
                return await dispatch(
                    index + 1,
                    next_request,
                )

            result = middleware.use(
                current_request,
                next_handler,
            )

            if inspect.isawaitable(result):
                result = await result

            return result

        return await dispatch(0, request)