
import inspect

from pynest.core.exceptions import ModuleDefinitionException
from pynest.core.resolution_context import ResolutionContext


class ControllerFactory:

    def __init__(self, module_registry):
        self.module_registry = module_registry

    def _validate(self, controller_class: type):

        if not inspect.isclass(controller_class):
            raise ModuleDefinitionException(
                "Controller must be a class."
            )

        controller_metadata = getattr(
            controller_class,
            "__pynest_controller__",
            None,
        )

        if controller_metadata is None:
            raise ModuleDefinitionException(
                f"{controller_class.__name__} is not decorated "
                "with @Controller."
            )

    def create(
        self,
        module_class: type,
        controller_class: type,
        context: ResolutionContext | None = None,
    ):

        self._validate(controller_class)

        return self.module_registry.instantiate(
            module_class,
            controller_class,
            context,
        )

    async def create_async(
        self,
        module_class: type,
        controller_class: type,
        context: ResolutionContext | None = None,
    ):

        self._validate(controller_class)

        return await self.module_registry.instantiate_async(
            module_class,
            controller_class,
            context,
        )
