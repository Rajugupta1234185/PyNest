
from pynest.core.container import Container
from pynest.core.exceptions import (
    CircularModuleImportException,
    ModuleDefinitionException,
    ModuleVisibilityException,
)
from pynest.core.resolution_context import ResolutionContext
from pynest.core.middleware_config import (
    MiddlewareConfigurationConsumer,
)


class ModuleRegistry:

    def __init__(self, container: Container):
        self.container = container

        self.modules = []
        self._visited = set()
        self._visiting = []

        self.middleware_consumer = MiddlewareConfigurationConsumer()
        self._middlewares_configured = False

    def register(self, root_module: type):

        self._visit(root_module)

        return self.modules

    def _get_metadata(self, module_class: type):

        metadata = getattr(
            module_class,
            "__pynest_module__",
            None,
        )

        if metadata is None:
            raise ModuleDefinitionException(
                f"{module_class.__name__} is not decorated "
                "with @Module"
            )

        return metadata

    def _visit(self, module_class: type):

        if module_class in self._visiting:
            chain = self._visiting + [module_class]

            path = " -> ".join(
                module.__name__ for module in chain
            )

            raise CircularModuleImportException(
                f"Circular module import detected: {path}"
            )

        if module_class in self._visited:
            return

        metadata = self._get_metadata(module_class)

        self._visiting.append(module_class)

        try:
            for imported_module in metadata.imports:
                self._visit(imported_module)

            for provider in metadata.providers:
                self.container.register(provider)

            self.modules.append(module_class)
            self._visited.add(module_class)

        finally:
            self._visiting.pop()

    # -----------------------------------------
    # Middleware configuration
    # -----------------------------------------

    def configure_middlewares(self):

        if self._middlewares_configured:
            return self.middleware_consumer.get_configurations()

        for module_class in self.modules:

            configure = getattr(
                module_class,
                "configure",
                None,
            )

            if configure is None:
                continue

            if not callable(configure):
                raise ModuleDefinitionException(
                    f"{module_class.__name__}.configure "
                    "must be callable."
                )

            try:
                module_instance = module_class()

                bound_configure = getattr(
                    module_instance,
                    "configure",
                )

                bound_configure(
                    self.middleware_consumer
                )

            except Exception as exc:
                raise ModuleDefinitionException(
                    f"Failed to configure middleware "
                    f"for module {module_class.__name__}: {exc}"
                ) from exc

        self._middlewares_configured = True

        return self.middleware_consumer.get_configurations()

    # -----------------------------------------
    # Find the module that owns a visible provider
    # -----------------------------------------

    def _find_provider_owner(
        self,
        requesting_module: type,
        token: object,
    ):

        metadata = self._get_metadata(requesting_module)

        if token in metadata.providers:
            return requesting_module

        owners = []

        for imported_module in metadata.imports:

            imported_metadata = self._get_metadata(
                imported_module
            )

            if token in imported_metadata.exports:
                owners.append(imported_module)

        if len(owners) > 1:
            raise ModuleVisibilityException(
                f"Provider {token!r} is exported by multiple "
                f"modules imported by {requesting_module.__name__}"
            )

        if owners:
            return owners[0]

        raise ModuleVisibilityException(
            f"Provider {token!r} is not accessible "
            f"from module {requesting_module.__name__}"
        )

    # -----------------------------------------
    # Synchronous module-aware resolution
    # -----------------------------------------

    def resolve(
        self,
        module_class: type,
        token: object,
        context: ResolutionContext | None = None,
    ):

        owner = self._find_provider_owner(
            module_class,
            token,
        )

        def dependency_resolver(dependency, stack):

            return self._resolve_from_owner(
                owner,
                dependency,
                stack,
                context,
            )

        return self.container.resolve_with(
            token,
            dependency_resolver,
            context,
        )

    def _resolve_from_owner(
        self,
        owner_module: type,
        token: object,
        stack: list,
        context: ResolutionContext | None = None,
    ):

        provider_owner = self._find_provider_owner(
            owner_module,
            token,
        )

        def dependency_resolver(dependency, next_stack):

            return self._resolve_from_owner(
                provider_owner,
                dependency,
                next_stack,
                context,
            )

        return self.container._resolve_with(
            token,
            stack,
            dependency_resolver,
            context,
        )

    # -----------------------------------------
    # Asynchronous module-aware resolution
    # -----------------------------------------

    async def resolve_async(
        self,
        module_class: type,
        token: object,
        context: ResolutionContext | None = None,
    ):

        owner = self._find_provider_owner(
            module_class,
            token,
        )

        async def dependency_resolver(dependency, stack):

            return await self._resolve_from_owner_async(
                owner,
                dependency,
                stack,
                context,
            )

        return await self.container.resolve_async_with(
            token,
            dependency_resolver,
            context,
        )

    async def _resolve_from_owner_async(
        self,
        owner_module: type,
        token: object,
        stack: list,
        context: ResolutionContext | None = None,
    ):

        provider_owner = self._find_provider_owner(
            owner_module,
            token,
        )

        async def dependency_resolver(dependency, next_stack):

            return await self._resolve_from_owner_async(
                provider_owner,
                dependency,
                next_stack,
                context,
            )

        return await self.container._resolve_async_with(
            token,
            stack,
            dependency_resolver,
            context,
        )

    # -----------------------------------------
    # Controller / class instantiation
    # -----------------------------------------

    def instantiate(
        self,
        module_class: type,
        implementation: type,
        context: ResolutionContext | None = None,
    ):

        def dependency_resolver(dependency, stack):
            return self._resolve_from_owner(
                module_class,
                dependency,
                stack,
                context,
            )

        return self.container._create_instance_with(
            implementation,
            [],
            dependency_resolver,
        )

    async def instantiate_async(
        self,
        module_class: type,
        implementation: type,
        context: ResolutionContext | None = None,
    ):

        async def dependency_resolver(dependency, stack):
            return await self._resolve_from_owner_async(
                module_class,
                dependency,
                stack,
                context,
            )

        return await self.container._create_instance_async_with(
            implementation,
            [],
            dependency_resolver,
        )
