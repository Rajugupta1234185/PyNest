
import inspect
import logging

from pynest.core.exceptions import ModuleDefinitionException
from pynest.decorators.module import _UNSET

from pynest.events.event_decorators import ON_EVENT_ATTRIBUTE
from pynest.events.event_emitter import EventEmitter


logger = logging.getLogger("pynest.events")


class EventDiscovery:

    def __init__(
        self,
        module_registry,
        event_emitter: EventEmitter,
    ):
        if not isinstance(event_emitter, EventEmitter):
            raise TypeError(
                "event_emitter must be an EventEmitter instance."
            )

        self.module_registry = module_registry
        self.event_emitter = event_emitter

        self._discovered_instances = {}
        self._unsubscribers = []

    # -----------------------------------------
    # Metadata inspection
    # -----------------------------------------

    @staticmethod
    def _get_metadata(handler):
        function = getattr(handler, "__func__", handler)

        return getattr(
            function,
            ON_EVENT_ATTRIBUTE,
            None,
        )

    def _get_event_methods(self, instance):
        methods = []

        for method_name, handler in inspect.getmembers(
            instance,
            predicate=callable,
        ):
            metadata = self._get_metadata(handler)

            if metadata is not None:
                methods.append(
                    (method_name, handler, metadata)
                )

        return methods

    @classmethod
    def _class_has_event_methods(cls, implementation):
        for _, member in inspect.getmembers(implementation):
            if not callable(member):
                continue

            if cls._get_metadata(member) is not None:
                return True

        return False

    # -----------------------------------------
    # Provider helpers
    # -----------------------------------------

    @staticmethod
    def _get_provider_scope(definition, implementation=None):
        scope = definition.get("scope")

        if scope is not None:
            return scope

        if implementation is not None:
            return getattr(
                implementation,
                "__pynest_scope__",
                "singleton",
            )

        return "singleton"

    async def _resolve_provider(
        self,
        module_class,
        definition,
    ):
        return await self.module_registry.resolve_async(
            module_class,
            definition["provide"],
        )

    # -----------------------------------------
    # Provider discovery
    # -----------------------------------------

    async def _discover_provider(
        self,
        module_class,
        provider,
    ):
        definition = self.module_registry._normalize_provider(
            provider
        )

        implementation = definition["use_class"]
        value = definition["use_value"]

        # -----------------------------------------
        # 1. Class-based providers
        # -----------------------------------------

        if implementation is not None:

            if not self._class_has_event_methods(implementation):
                return None

            scope = self._get_provider_scope(
                definition,
                implementation,
            )

            if scope == "request":
                raise ModuleDefinitionException(
                    f"Event listener provider "
                    f"{implementation.__name__} cannot use "
                    "request scope."
                )

            instance = await self._resolve_provider(
                module_class,
                definition,
            )

        # -----------------------------------------
        # 2. Explicit value providers
        # -----------------------------------------

        elif value is not _UNSET:

            instance = value

            if instance is None:
                return None

            methods = self._get_event_methods(instance)

            if not methods:
                return None

            scope = self._get_provider_scope(
                definition,
                type(instance),
            )

            if scope == "request":
                raise ModuleDefinitionException(
                    "Event listener value providers cannot "
                    "use request scope."
                )

            return instance, methods

        # -----------------------------------------
        # 3. Factory providers
        # -----------------------------------------

        elif definition["use_factory"] is not None:

            scope = self._get_provider_scope(definition)

            if scope == "request":
                logger.warning(
                    "Skipping request-scoped event factory "
                    "provider '%s'.",
                    definition["provide"],
                )
                return None

            instance = await self._resolve_provider(
                module_class,
                definition,
            )

        # -----------------------------------------
        # 4. Alias providers
        # -----------------------------------------

        elif definition["use_existing"] is not None:

            scope = self._get_provider_scope(definition)

            if scope == "request":
                logger.warning(
                    "Skipping request-scoped event alias "
                    "provider '%s'.",
                    definition["provide"],
                )
                return None

            instance = await self._resolve_provider(
                module_class,
                definition,
            )

        else:
            return None

        if instance is None:
            return None

        methods = self._get_event_methods(instance)

        if not methods:
            return None

        scope = self._get_provider_scope(
            definition,
            type(instance),
        )

        if scope == "request":
            raise ModuleDefinitionException(
                f"Event listener provider "
                f"{type(instance).__name__} cannot use "
                "request scope."
            )

        return instance, methods

    # -----------------------------------------
    # Registration planning
    # -----------------------------------------

    def _build_registration_plan(self, discovered_providers):
        registration_plan = []
        staged_instances = {}

        for instance, methods in discovered_providers:

            instance_id = id(instance)

            if (
                instance_id in self._discovered_instances
                or instance_id in staged_instances
            ):
                continue

            staged_instances[instance_id] = instance

            for method_name, handler, metadata in methods:

                registration_plan.append(
                    (
                        metadata,
                        handler,
                        instance_id,
                    )
                )

        return registration_plan, staged_instances

    # -----------------------------------------
    # Atomic listener registration
    # -----------------------------------------

    def _register_listeners(
        self,
        registration_plan,
        staged_instances,
    ):
        registered_unsubscribers = []

        try:
            for metadata, handler, instance_id in registration_plan:

                if metadata.once:
                    unsubscribe = self.event_emitter.once(
                        metadata.event,
                        handler,
                    )
                else:
                    unsubscribe = self.event_emitter.on(
                        metadata.event,
                        handler,
                    )

                registered_unsubscribers.append(unsubscribe)

        except Exception:
            for unsubscribe in reversed(
                registered_unsubscribers
            ):
                try:
                    unsubscribe()
                except Exception:
                    logger.exception(
                        "Failed to roll back event listener registration."
                    )

            raise

        self._unsubscribers.extend(
            registered_unsubscribers
        )

        self._discovered_instances.update(
            staged_instances
        )

        return len(registered_unsubscribers)

    # -----------------------------------------
    # Public discovery API
    # -----------------------------------------

    async def discover(self) -> int:
        discovered_providers = []

        for module_class in self.module_registry.modules:

            module_metadata = self.module_registry._get_metadata(
                module_class
            )

            for provider in module_metadata.providers:

                result = await self._discover_provider(
                    module_class,
                    provider,
                )

                if result is not None:
                    discovered_providers.append(result)

        registration_plan, staged_instances = (
            self._build_registration_plan(
                discovered_providers
            )
        )

        discovered_count = self._register_listeners(
            registration_plan,
            staged_instances,
        )

        logger.info(
            "Discovered %d event listener(s).",
            discovered_count,
        )

        return discovered_count

    # -----------------------------------------
    # Cleanup
    # -----------------------------------------

    async def close(self):
        for unsubscribe in reversed(self._unsubscribers):
            try:
                unsubscribe()
            except Exception:
                logger.exception(
                    "Failed to unregister event listener."
                )

        self._unsubscribers.clear()
        self._discovered_instances.clear()

        logger.info("Event listener discovery closed.")
