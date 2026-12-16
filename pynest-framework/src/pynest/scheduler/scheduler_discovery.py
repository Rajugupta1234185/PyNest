
import inspect
import logging
from dataclasses import replace

from pynest.core.exceptions import ModuleDefinitionException
from pynest.decorators.module import _UNSET

from pynest.scheduler.scheduler_job import (
    SCHEDULED_JOBS_ATTRIBUTE,
)

from pynest.scheduler.scheduler_registry import SchedulerRegistry


logger = logging.getLogger("pynest.scheduler")


class SchedulerDiscovery:

    def __init__(
        self,
        module_registry,
        scheduler_registry: SchedulerRegistry,
    ):
        if not isinstance(scheduler_registry, SchedulerRegistry):
            raise TypeError(
                "scheduler_registry must be a SchedulerRegistry instance."
            )

        self.module_registry = module_registry
        self.scheduler_registry = scheduler_registry

        # Keep strong references to discovered instances.
        # This prevents Python from reusing their object IDs.
        self._discovered_instances: dict[int, object] = {}

    # -----------------------------------------
    # Metadata inspection
    # -----------------------------------------

    @staticmethod
    def _get_metadata(handler):
        function = getattr(handler, "__func__", handler)

        return getattr(
            function,
            SCHEDULED_JOBS_ATTRIBUTE,
            (),
        )

    def _get_scheduled_methods(self, instance):
        methods = []

        for method_name, handler in inspect.getmembers(
            instance,
            predicate=callable,
        ):
            metadata_items = self._get_metadata(handler)

            if metadata_items:
                methods.append(
                    (method_name, handler, metadata_items)
                )

        return methods

    @classmethod
    def _class_has_scheduled_methods(cls, implementation):
        for _, member in inspect.getmembers(implementation):
            if not callable(member):
                continue

            if cls._get_metadata(member):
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

    @staticmethod
    def _is_factory_provider(definition):
        return definition.get("use_factory") is not None

    @staticmethod
    def _is_alias_provider(definition):
        return definition.get("use_existing") is not None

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
    # Job naming
    # -----------------------------------------

    @staticmethod
    def _create_job_metadata(
        metadata,
        instance,
        method_name,
    ):
        if metadata.name is not None:
            return metadata

        generated_name = (
            f"{type(instance).__qualname__}.{method_name}"
        )

        return replace(
            metadata,
            name=generated_name,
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

            if not self._class_has_scheduled_methods(
                implementation
            ):
                return None

            scope = self._get_provider_scope(
                definition,
                implementation,
            )

            if scope == "request":
                raise ModuleDefinitionException(
                    f"Scheduled provider "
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

            methods = self._get_scheduled_methods(instance)

            if not methods:
                return None

            scope = self._get_provider_scope(definition)

            if scope == "request":
                raise ModuleDefinitionException(
                    "Scheduled value providers cannot use "
                    "request scope."
                )

            return instance, methods

        # -----------------------------------------
        # 3. Factory providers
        # -----------------------------------------

        elif self._is_factory_provider(definition):

            scope = self._get_provider_scope(definition)

            if scope == "request":
                logger.warning(
                    "Skipping request-scoped factory provider '%s'. "
                    "Scheduled jobs cannot use request-scoped providers.",
                    definition["provide"],
                )
                return None

            # Factory providers must be resolved because their
            # returned instance may contain scheduled methods.
            instance = await self._resolve_provider(
                module_class,
                definition,
            )

        # -----------------------------------------
        # 4. Alias providers
        # -----------------------------------------

        elif self._is_alias_provider(definition):

            scope = self._get_provider_scope(definition)

            if scope == "request":
                logger.warning(
                    "Skipping request-scoped alias provider '%s'.",
                    definition["provide"],
                )
                return None

            # Resolve the alias through the normal DI system.
            # The returned object is the aliased provider instance.
            instance = await self._resolve_provider(
                module_class,
                definition,
            )

        # -----------------------------------------
        # 5. Unsupported provider definitions
        # -----------------------------------------

        else:
            return None

        if instance is None:
            return None

        methods = self._get_scheduled_methods(instance)

        if not methods:
            return None

        scope = self._get_provider_scope(
            definition,
            type(instance),
        )

        if scope == "request":
            raise ModuleDefinitionException(
                f"Scheduled provider "
                f"{type(instance).__name__} cannot use "
                "request scope."
            )

        return instance, methods

    # -----------------------------------------
    # Atomic registration
    # -----------------------------------------

    def _build_registration_plan(self, discovered_providers):
        registration_plan = []
        staged_instances = {}

        existing_names = {
            job.name
            for job in self.scheduler_registry.get_jobs()
        }

        planned_names = set(existing_names)

        for instance, methods in discovered_providers:

            instance_id = id(instance)

            if (
                instance_id in self._discovered_instances
                or instance_id in staged_instances
            ):
                continue

            staged_instances[instance_id] = instance

            for method_name, handler, metadata_items in methods:

                for metadata in metadata_items:

                    job_metadata = self._create_job_metadata(
                        metadata,
                        instance,
                        method_name,
                    )

                    name = job_metadata.name

                    if name in planned_names:
                        raise ModuleDefinitionException(
                            f"Duplicate scheduled job name: '{name}'."
                        )

                    planned_names.add(name)

                    registration_plan.append(
                        (
                            job_metadata,
                            handler,
                            instance_id,
                        )
                    )

        return registration_plan, staged_instances

    def _register_jobs(
        self,
        registration_plan,
        staged_instances,
    ):
        registered_names = []

        try:
            for metadata, handler, instance_id in registration_plan:

                registered_job = self.scheduler_registry.add_job(
                    metadata,
                    handler,
                )

                registered_names.append(
                    registered_job.name
                )

        except Exception:
            # Roll back every job registered during this discovery
            # attempt so that the next attempt starts cleanly.
            for name in reversed(registered_names):
                self.scheduler_registry.remove_job(name)

            raise

        # Commit discovered instances only after every job
        # has been registered successfully.
        self._discovered_instances.update(
            staged_instances
        )

        return len(registered_names)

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

        discovered_count = self._register_jobs(
            registration_plan,
            staged_instances,
        )

        logger.info(
            "Discovered %d scheduled job(s).",
            discovered_count,
        )

        return discovered_count
