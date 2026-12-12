
import pytest

from pynest import Controller, Injectable, Module
from pynest.core.container import Container
from pynest.core.module_registry import ModuleRegistry
from pynest.core.controller_factory import ControllerFactory
from pynest.core.exceptions import ModuleDefinitionException


def test_controller_factory_injects_dependencies():

    @Injectable()
    class UserService:
        def get_users(self):
            return ["Alice", "Bob"]

    @Controller("/users")
    class UserController:
        def __init__(self, service: UserService):
            self.service = service

    @Module(providers=[UserService], controllers=[UserController])
    class UserModule:
        pass

    registry = ModuleRegistry(Container())
    registry.register(UserModule)

    factory = ControllerFactory(registry)

    controller = factory.create(UserModule, UserController)

    assert isinstance(controller, UserController)
    assert isinstance(controller.service, UserService)
    assert controller.service.get_users() == ["Alice", "Bob"]


def test_controller_factory_rejects_invalid_controller():

    class InvalidController:
        pass

    factory = ControllerFactory(ModuleRegistry(Container()))

    with pytest.raises(ModuleDefinitionException):
        factory.create(object, InvalidController)
