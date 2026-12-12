
import inspect

from pynest.core.exception_filter import ExceptionFilter
from pynest.core.exceptions import ModuleDefinitionException


class ExceptionFilterConsumer:

    def __init__(self, module_registry):
        self.module_registry = module_registry

    async def handle(
        self,
        module_class: type,
        filters: tuple[type, ...],
        exception: Exception,
        context,
        resolution_context=None,
    ):

        for filter_class in filters:

            if not inspect.isclass(filter_class):
                raise ModuleDefinitionException(
                    "Exception filter must be a class."
                )

            if not issubclass(filter_class, ExceptionFilter):
                raise ModuleDefinitionException(
                    f"{filter_class.__name__} must implement ExceptionFilter."
                )

            caught_exceptions = getattr(
                filter_class,
                "__pynest_catch_exceptions__",
                (),
            )

            if not isinstance(caught_exceptions, tuple) or not all(
                inspect.isclass(exc) and issubclass(exc, Exception)
                for exc in caught_exceptions
            ):
                raise ModuleDefinitionException(
                    f"{filter_class.__name__} has invalid exception types."
                )

            # Empty Catch() means catch all exceptions.
            if caught_exceptions and not isinstance(
                exception,
                caught_exceptions,
            ):
                continue

            # Instantiate the exception filter.
            exception_filter = (
                await self.module_registry.instantiate_async(
                    module_class,
                    filter_class,
                    resolution_context,
                )
            )

            # Register the filter in the request lifecycle.
            if resolution_context is not None:
                resolution_context.set(
                    filter_class,
                    exception_filter,
                )

                # Initialize lifecycle hooks.
                await resolution_context.initialize_instance(
                    exception_filter
                )

            # Execute the filter.
            result = exception_filter.catch(
                exception,
                context,
            )

            if inspect.isawaitable(result):
                result = await result

            return result

        return None
