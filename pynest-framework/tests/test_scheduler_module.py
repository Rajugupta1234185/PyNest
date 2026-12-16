
import pytest

from pynest.core.container import Container
from pynest.core.module_registry import ModuleRegistry
from pynest.decorators.module import Module

from pynest.scheduler import (
    SchedulerModule,
    SchedulerRegistry,
    SchedulerService,
)


def test_scheduler_module_is_valid_module():
    assert hasattr(
        SchedulerModule,
        "__pynest_module__",
    )


def test_scheduler_module_registers_expected_providers():
    metadata = SchedulerModule.__pynest_module__

    assert SchedulerRegistry in metadata.providers
    assert SchedulerService in metadata.providers

    assert SchedulerRegistry in metadata.exports
    assert SchedulerService in metadata.exports


@pytest.mark.asyncio
async def test_scheduler_service_resolves_registry():
    @Module(imports=[SchedulerModule])
    class AppModule:
        pass

    container = Container()
    module_registry = ModuleRegistry(container)

    module_registry.register(AppModule)

    service = await module_registry.resolve_async(
        SchedulerModule,
        SchedulerService,
    )

    registry = await module_registry.resolve_async(
        SchedulerModule,
        SchedulerRegistry,
    )

    assert isinstance(service, SchedulerService)
    assert isinstance(registry, SchedulerRegistry)
    assert service.registry is registry


@pytest.mark.asyncio
async def test_scheduler_providers_are_singletons():
    @Module(imports=[SchedulerModule])
    class AppModule:
        pass

    container = Container()
    module_registry = ModuleRegistry(container)

    module_registry.register(AppModule)

    first = await module_registry.resolve_async(
        SchedulerModule,
        SchedulerService,
    )

    second = await module_registry.resolve_async(
        SchedulerModule,
        SchedulerService,
    )

    assert first is second
