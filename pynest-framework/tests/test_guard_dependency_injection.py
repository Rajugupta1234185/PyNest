
import pytest

from pynest.core.container import Container
from pynest.core.module_registry import ModuleRegistry
from pynest.core.guard_consumer import GuardConsumer
from pynest.core.guards import CanActivate
from pynest.core.execution_context import ExecutionContext
from pynest.decorators.module import Module


class AuthService:

    def is_authenticated(self):
        return True


class AuthGuard(CanActivate):

    def __init__(self, auth_service: AuthService):
        self.auth_service = auth_service

    def can_activate(self, context):
        return self.auth_service.is_authenticated()


@Module(
    providers=[AuthService],
)
class AppModule:
    pass


@pytest.mark.asyncio
async def test_guard_receives_injected_dependency():

    container = Container()

    module_registry = ModuleRegistry(container)
    module_registry.register(AppModule)

    guard_consumer = GuardConsumer(module_registry)

    execution_context = ExecutionContext(
        controller_class=object,
        handler=lambda: None,
    )

    result = await guard_consumer.can_activate(
        module_class=AppModule,
        guards=(AuthGuard,),
        execution_context=execution_context,
    )

    assert result is True


@pytest.mark.asyncio
async def test_guard_dependency_is_resolved_from_module():

    container = Container()

    module_registry = ModuleRegistry(container)
    module_registry.register(AppModule)

    guard = await module_registry.instantiate_async(
        AppModule,
        AuthGuard,
    )

    assert isinstance(guard, AuthGuard)
    assert isinstance(guard.auth_service, AuthService)
