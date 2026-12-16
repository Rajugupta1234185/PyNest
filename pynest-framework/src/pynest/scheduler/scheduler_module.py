
from pynest.decorators.module import Module

from pynest.scheduler.scheduler_registry import SchedulerRegistry
from pynest.scheduler.scheduler_service import SchedulerService


@Module(
    providers=[
        SchedulerRegistry,
        SchedulerService,
    ],
    exports=[
        SchedulerRegistry,
        SchedulerService,
    ],
)
class SchedulerModule:
    """
    Provides application-wide scheduling capabilities.

    Import SchedulerModule into your root application module
    to enable scheduled jobs.
    """
