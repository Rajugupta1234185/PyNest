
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
from pynest.decorators.module import (
    DynamicModule,
    ModuleMetadata,
    Provider,
    _UNSET,
)


class ModuleRegistry:

    def __init__(self, container: Container):
        self.container = container

        self.modules = []
        self._visited = set()
        self._visiting = []

        self._dynamic_modules = {}

        # Tokens marked as unique providers must not be registered
        # by more than one module in the same registry.
        self._unique_provider_owners = {}

        self.middleware_consumer = MiddlewareConfigurationConsumer()
        self._middlewares_configured = False

    # -----------------------------------------
    # Dynamic module materialization
    # -----------------------------------------

    def _materialize_module(self, module):
        if not isinstance(module, DynamicModule):
            return module

        cache_key = id(module)

        if cache_key in self._dynamic_modules:
            return self._dynamic_modules[cache_key]

        base_module = module.module

        if not isinstance(base_module, type):
            raise ModuleDefinitionException(
                "DynamicModule.module must be a module class."
            )

        base_metadata = self._get_metadata(base_module)

        if not isinstance(module.global_module, bool):
            raise ModuleDefinitionException(
                "DynamicModule.global_module must be a boolean."
            )

        dynamic_metadata = ModuleMetadata(
            providers=(
                tuple(base_metadata.providers)
                + tuple(module.providers)
            ),
            controllers=(
                tuple(base_metadata.controllers)
                + tuple(module.controllers)
            ),
            imports=(
                tuple(base_metadata.imports)
                + tuple(module.imports)
            ),
            exports=tuple(dict.fromkeys(
                tuple(base_metadata.exports)
                + tuple(module.exports)
            )),
            gateways=(
                tuple(getattr(base_metadata, "gateways", ()))
                + tuple(getattr(module, "gateways", ()))
            ),
        )

        dynamic_class = type(
            f"{base_module.__name__}Dynamic",
            (base_module,),
            {
                "__module__": base_module.__module__,
                "__pynest_module__": dynamic_metadata,
                "__pynest_dynamic_module__": True,
                "__pynest_global__": (
                    module.global_module
                    or getattr(
                        base_module,
                        "__pynest_global__",
                        False,
                    )
                ),
            },
        )

        self._dynamic_modules[cache_key] = dynamic_class

        return dynamic_class

    # -----------------------------------------
    # Provider normalization
    # -----------------------------------------

    def _normalize_provider(self, provider):

        if isinstance(provider, type):
            return {
                "provide": provider,
                "use_class": provider,
                "use_factory": None,
                "use_value": _UNSET,
                "use_existing": None,
                "inject": (),
                "scope": None,
            }

        if isinstance(provider, Provider):
            definition = {
                "provide": provider.provide,
                "use_class": provider.use_class,
                "use_factory": provider.use_factory,
                "use_value": provider.use_value,
                "use_existing": provider.use_existing,
                "inject": tuple(provider.inject),
                "scope": provider.scope,
            }

        elif isinstance(provider, dict):

            allowed = {
                "provide",
                "use_class",
                "use_factory",
                "use_value",
                "use_existing",
                "inject",
                "scope",
            }

            unknown = set(provider) - allowed

            if unknown:
                raise ModuleDefinitionException(
                    f"Unknown provider options: {sorted(unknown)!r}"
                )

            definition = {
                "provide": provider.get("provide"),
                "use_class": provider.get("use_class"),
                "use_factory": provider.get("use_factory"),
                "use_value": provider.get("use_value", _UNSET),
                "use_existing": provider.get("use_existing"),
                "inject": tuple(provider.get("inject", ())),
                "scope": provider.get("scope"),
            }

        else:
            raise ModuleDefinitionException(
                f"Invalid provider definition: {provider!r}"
            )

        token = definition["provide"]

        if token is None:
            raise ModuleDefinitionException(
                "Provider must define a non-None 'provide' token."
            )

        strategies = [
            definition["use_class"] is not None,
            definition["use_factory"] is not None,
            definition["use_value"] is not _UNSET,
            definition["use_existing"] is not None,
        ]

        if sum(strategies) != 1:
            raise ModuleDefinitionException(
                f"Provider {token!r} must define exactly one of "
                "use_class, use_factory, use_value, or use_existing."
            )

        if definition["use_class"] is not None:
            if not isinstance(definition["use_class"], type):
                raise ModuleDefinitionException(
                    f"use_class for {token!r} must be a class."
                )

        if definition["use_factory"] is not None:
            if not callable(definition["use_factory"]):
                raise ModuleDefinitionException(
                    f"use_factory for {token!r} must be callable."
                )

        if definition["use_existing"] is not None:
            if definition["use_existing"] == token:
                raise ModuleDefinitionException(
                    "A provider cannot alias itself."
                )

        if definition["scope"] is not None:
            if definition["scope"] not in (
                "singleton",
                "transient",
                "request",
            ):
                raise ModuleDefinitionException(
                    f"Invalid provider scope: {definition['scope']!r}"
                )

        return definition

    def _provider_token(self, provider):
        return self._normalize_provider(provider)["provide"]

    # -----------------------------------------
    # Unique provider validation
    # -----------------------------------------

    def _validate_unique_providers(
        self,
        module_class: type,
        providers: tuple,
    ):
        pending = {}

        for provider in providers:
            token = self._provider_token(provider)

            if not getattr(
                token,
                "__pynest_unique_provider__",
                False,
            ):
                continue

            existing_owner = self._unique_provider_owners.get(token)

            if existing_owner is not None:
                raise ModuleDefinitionException(
                    f"Unique provider {token!r} is already registered "
                    f"by module {existing_owner.__name__}; "
                    f"it cannot also be registered by "
                    f"{module_class.__name__}."
                )

            if token in pending:
                raise ModuleDefinitionException(
                    f"Unique provider {token!r} is declared more "
                    f"than once in module {module_class.__name__}."
                )

            pending[token] = module_class

        return pending

    # -----------------------------------------
    # Provider registration
    # -----------------------------------------

    def _register_provider(self, provider):
        definition = self._normalize_provider(provider)

        token = definition["provide"]
        implementation = definition["use_class"]
        factory = definition["use_factory"]
        value = definition["use_value"]
        existing = definition["use_existing"]
        inject = definition["inject"]
        scope = definition["scope"]

        if implementation is not None:
            self.container.register(
                token,
                implementation,
                scope=scope,
            )
            return

        if factory is not None:
            self.container.register_factory(
                token,
                factory,
                inject=inject,
                scope=scope,
            )
            return

        if value is not _UNSET:
            self.container.register_factory(
                token,
                lambda: value,
                inject=(),
                scope=scope,
            )
            return

        if existing is not None:
            self.container.register_factory(
                token,
                lambda instance: instance,
                inject=(existing,),
                scope=scope,
            )

    # -----------------------------------------
    # Module registration
    # -----------------------------------------

    def register(self, root_module: type):

        root_module = self._materialize_module(root_module)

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

        module_class = self._materialize_module(module_class)

        if not isinstance(module_class, type):
            raise ModuleDefinitionException(
                f"Invalid module definition: {module_class!r}"
            )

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
            resolved_imports = tuple(
                self._materialize_module(imported_module)
                for imported_module in metadata.imports
            )

            resolved_metadata = ModuleMetadata(
                providers=tuple(metadata.providers),
                controllers=tuple(metadata.controllers),
                imports=resolved_imports,
                exports=tuple(metadata.exports),
                gateways=tuple(
                    getattr(metadata, "gateways", ())
                ),
            )

            module_class.__pynest_module__ = resolved_metadata

            for imported_module in resolved_imports:
                self._visit(imported_module)

            # Validate all unique tokens before registering this
            # module's providers, avoiding partial registration
            # when a duplicate is detected within the module.
            pending_unique = self._validate_unique_providers(
                module_class,
                resolved_metadata.providers,
            )

            for provider in resolved_metadata.providers:
                self._register_provider(provider)

            self._unique_provider_owners.update(pending_unique)

            self.modules.append(module_class)

            self._visited.add(module_class)

        finally:
            self._visiting.pop()

    # -----------------------------------------
    # Global module helpers
    # -----------------------------------------

    def _is_global_module(self, module_class: type) -> bool:

        return bool(
            getattr(
                module_class,
                "__pynest_global__",
                False,
            )
        )

    def _find_global_provider_owners(self, token: object):

        owners = []

        for registered_module in self.modules:

            if not self._is_global_module(registered_module):
                continue

            metadata = self._get_metadata(registered_module)

            if token in metadata.exports:
                owners.append(registered_module)

        return owners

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
    # Find provider owner
    # -----------------------------------------

    def _find_provider_owner(
        self,
        requesting_module: type,
        token: object,
    ):

        metadata = self._get_metadata(requesting_module)

        local_tokens = {
            self._provider_token(provider)
            for provider in metadata.providers
        }

        if token in local_tokens:
            return requesting_module

        owners = []

        for imported_module in metadata.imports:

            imported_metadata = self._get_metadata(
                imported_module
            )

            if token in imported_metadata.exports:
                owner = self._find_exported_provider_owner(
                    imported_module, token
                )
                if owner is not None:
                    owners.append(owner)

        if len(owners) > 1:
            raise ModuleVisibilityException(
                f"Provider {token!r} is exported by multiple "
                f"modules imported by {requesting_module.__name__}"
            )

        if owners:
            return owners[0]

        global_owners = self._find_global_provider_owners(token)

        if len(global_owners) > 1:
            raise ModuleVisibilityException(
                f"Provider {token!r} is exported by multiple "
                "global modules."
            )

        if global_owners:
            return global_owners[0]

        raise ModuleVisibilityException(
            f"Provider {token!r} is not accessible "
            f"from module {requesting_module.__name__}"
        )

    def _find_exported_provider_owner(self, module_class, token, visited=None):
        """Resolve a token re-exported through one or more imported modules."""
        visited = set() if visited is None else visited
        if module_class in visited:
            return None
        visited.add(module_class)
        metadata = self._get_metadata(module_class)
        local_tokens = {self._provider_token(p) for p in metadata.providers}
        if token in local_tokens:
            return module_class
        if token not in metadata.exports:
            return None
        matches = []
        for imported in metadata.imports:
            imported_metadata = self._get_metadata(imported)
            if token in imported_metadata.exports:
                owner = self._find_exported_provider_owner(
                    imported, token, visited.copy()
                )
                if owner is not None:
                    matches.append(owner)
        if len(matches) > 1:
            raise ModuleVisibilityException(
                f"Provider {token!r} is exported by multiple modules imported by {module_class.__name__}"
            )
        return matches[0] if matches else None

    # -----------------------------------------
    # Synchronous module-aware resolution
    # -----------------------------------------

    def resolve(
        self,
        module_class: type,
        token: object,
        context: ResolutionContext | None = None,
    ):

        module_class = self._materialize_module(module_class)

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

        module_class = self._materialize_module(module_class)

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

        module_class = self._materialize_module(module_class)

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

        module_class = self._materialize_module(module_class)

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
