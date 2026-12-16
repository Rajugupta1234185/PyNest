
import pytest

from pynest.core.container import Container
from pynest.core.exceptions import ModuleDefinitionException
from pynest.core.module_registry import ModuleRegistry
from pynest.decorators.module import Module, Provider

from pynest.scheduler import (
    Cron,
    Interval,
    SchedulerRegistry,
    Timeout,
)
from pynest.scheduler.scheduler_discovery import SchedulerDiscovery


@pytest.mark.asyncio
async def test_discovers_interval_provider():

    class TaskService:

        @Interval(1000, name="heartbeat")
        async def heartbeat(self):
            pass

    @Module(providers=[TaskService])
    class TaskModule:
        pass

    module_registry = ModuleRegistry(Container())
    module_registry.register(TaskModule)

    scheduler_registry = SchedulerRegistry()
    discovery = SchedulerDiscovery(
        module_registry,
        scheduler_registry,
    )

    count = await discovery.discover()

    assert count == 1
    assert scheduler_registry.get_job("heartbeat") is not None


@pytest.mark.asyncio
async def test_discovers_multiple_scheduled_methods():

    class TaskService:

        @Interval(1000, name="interval-task")
        async def interval_task(self):
            pass

        @Timeout(2000, name="timeout-task")
        async def timeout_task(self):
            pass

        @Cron("* * * * *", name="cron-task")
        async def cron_task(self):
            pass

    @Module(providers=[TaskService])
    class TaskModule:
        pass

    module_registry = ModuleRegistry(Container())
    module_registry.register(TaskModule)

    scheduler_registry = SchedulerRegistry()
    discovery = SchedulerDiscovery(
        module_registry,
        scheduler_registry,
    )

    count = await discovery.discover()

    assert count == 3
    assert scheduler_registry.get_job("interval-task")
    assert scheduler_registry.get_job("timeout-task")
    assert scheduler_registry.get_job("cron-task")


@pytest.mark.asyncio
async def test_uses_same_singleton_provider_instance():

    class TaskService:

        @Interval(1000, name="heartbeat")
        async def heartbeat(self):
            pass

    @Module(providers=[TaskService])
    class TaskModule:
        pass

    container = Container()
    module_registry = ModuleRegistry(container)
    module_registry.register(TaskModule)

    scheduler_registry = SchedulerRegistry()
    discovery = SchedulerDiscovery(
        module_registry,
        scheduler_registry,
    )

    await discovery.discover()

    resolved = await module_registry.resolve_async(
        TaskModule,
        TaskService,
    )

    job = scheduler_registry.get_job("heartbeat")

    assert job is not None
    assert job.handler.__self__ is resolved


@pytest.mark.asyncio
async def test_ignores_providers_without_scheduled_methods():

    class OrdinaryService:
        pass

    @Module(providers=[OrdinaryService])
    class TaskModule:
        pass

    module_registry = ModuleRegistry(Container())
    module_registry.register(TaskModule)

    scheduler_registry = SchedulerRegistry()
    discovery = SchedulerDiscovery(
        module_registry,
        scheduler_registry,
    )

    count = await discovery.discover()

    assert count == 0
    assert scheduler_registry.get_jobs() == ()


@pytest.mark.asyncio
async def test_rejects_request_scoped_scheduled_provider():

    class TaskService:

        @Interval(1000, name="heartbeat")
        async def heartbeat(self):
            pass

    provider = Provider(
        provide=TaskService,
        use_class=TaskService,
        scope="request",
    )

    @Module(providers=[provider])
    class TaskModule:
        pass

    module_registry = ModuleRegistry(Container())
    module_registry.register(TaskModule)

    discovery = SchedulerDiscovery(
        module_registry,
        SchedulerRegistry(),
    )

    with pytest.raises(
        ModuleDefinitionException,
        match="request scope",
    ):
        await discovery.discover()


@pytest.mark.asyncio
async def test_discovery_does_not_duplicate_singleton_jobs():

    class TaskService:

        @Interval(1000, name="heartbeat")
        async def heartbeat(self):
            pass

    @Module(providers=[TaskService])
    class TaskModule:
        pass

    module_registry = ModuleRegistry(Container())
    module_registry.register(TaskModule)

    scheduler_registry = SchedulerRegistry()
    discovery = SchedulerDiscovery(
        module_registry,
        scheduler_registry,
    )

    first_count = await discovery.discover()
    second_count = await discovery.discover()

    assert first_count == 1
    assert second_count == 0
    assert len(scheduler_registry.get_jobs()) == 1


@pytest.mark.asyncio
async def test_discovers_use_value_provider():

    class TaskService:

        @Interval(1000, name="value-task")
        async def run(self):
            pass

    instance = TaskService()

    provider = Provider(
        provide=TaskService,
        use_value=instance,
    )

    @Module(providers=[provider])
    class TaskModule:
        pass

    module_registry = ModuleRegistry(Container())
    module_registry.register(TaskModule)

    scheduler_registry = SchedulerRegistry()
    discovery = SchedulerDiscovery(
        module_registry,
        scheduler_registry,
    )

    count = await discovery.discover()

    assert count == 1

    job = scheduler_registry.get_job("value-task")

    assert job is not None
    assert job.handler.__self__ is instance
