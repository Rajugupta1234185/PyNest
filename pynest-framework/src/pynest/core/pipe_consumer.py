
import inspect

from pynest.core.pipe import Pipe
from pynest.core.exceptions import ModuleDefinitionException


class PipeConsumer:

    def __init__(self, module_registry):
        self.module_registry = module_registry

    async def execute(
        self,
        module_class: type,
        pipes: tuple[type, ...],
        value,
        metadata,
        resolution_context,
    ):

        result = value

        for pipe_class in pipes:

            if not inspect.isclass(pipe_class):
                raise ModuleDefinitionException(
                    "Pipe must be a class."
                )

            if not issubclass(pipe_class, Pipe):
                raise ModuleDefinitionException(
                    f"{pipe_class.__name__} must implement Pipe."
                )

            pipe = await self.module_registry.instantiate_async(
                module_class,
                pipe_class,
                resolution_context,
            )

            resolution_context.set(
                pipe_class,
                pipe,
            )

            await resolution_context.initialize_instance(pipe)

            transformed = pipe.transform(
                result,
                metadata,
            )

            if inspect.isawaitable(transformed):
                transformed = await transformed

            result = transformed

        return result
