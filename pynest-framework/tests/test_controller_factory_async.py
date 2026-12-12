import pytest

from pynest import Controller, Injectable, Module
from pynest.core.container import Container
from pynest.core.module_registry import ModuleRegistry
from pynest.core.controller_factory import ControllerFactory


@pytest.mark.asyncio
async def test_async_controller_creation():

    @Injectable()
    class UserService:
        def get_users(self):
            return ["Alice", "Bob"]

    @Controller("/users")
    class UserController:

        def __init__(self, service: UserService):
            self.service = service

    @Module(
        providers=[UserService],
        controllers=[UserController],
    )
    class UserModule:
        pass

    registry = ModuleRegistry(Container())
    registry.register(UserModule)

    factory = ControllerFactory(registry)

    controller = await factory.create_async(
        UserModule,
        UserController,
    )

    assert isinstance(controller, UserController)
    assert isinstance(controller.service, UserService)
    assert controller.service.get_users() == ["Alice", "Bob"]