
import inspect

from pynest.core.guards import CanActivate
from pynest.core.exceptions import ModuleDefinitionException


class GuardConsumer:

    def __init__(self, module_registry):
        self.module_registry = module_registry

    async def can_activate(
        self,
        module_class: type,
        guards: tuple[type, ...],
        execution_context,
        resolution_context=None,
    ) -> bool:

        for guard_class in guards:

            if not inspect.isclass(guard_class):
                raise ModuleDefinitionException(
                    "Guard must be a class."
                )

            if not issubclass(guard_class, CanActivate):
                raise ModuleDefinitionException(
                    f"{guard_class.__name__} must implement CanActivate."
                )

            guard = await self.module_registry.instantiate_async(
                module_class,
                guard_class,
                resolution_context,
            )

            # Track request-scoped guard lifecycle.
            scope = getattr(
                guard_class,
                "__pynest_scope__",
                "singleton",
            )

            if scope == "request" and resolution_context is not None:

                if not resolution_context.contains(guard_class):
                    resolution_context.set(
                        guard_class,
                        guard,
                    )

                await resolution_context.initialize_instance(guard)

            result = guard.can_activate(execution_context)

            if inspect.isawaitable(result):
                result = await result

            if not isinstance(result, bool):
                raise ModuleDefinitionException(
                    f"{guard_class.__name__}.can_activate() "
                    "must return a boolean."
                )

            if not result:
                return False

        return True
