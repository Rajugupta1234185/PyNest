
import pytest

from pynest import Container, Module, ModuleRegistry
from pynest.core.exceptions import (
    CircularModuleImportException,
    ModuleDefinitionException,
)


def test_register_module_providers():

    class UserService:
        pass

    @Module(providers=[UserService])
    class UserModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)

    registry.register(UserModule)

    service = container.resolve(UserService)

    assert isinstance(service, UserService)


def test_register_imported_modules():

    class UserService:
        pass

    class ChatService:
        pass

    @Module(providers=[UserService])
    class UserModule:
        pass

    @Module(
        imports=[UserModule],
        providers=[ChatService],
    )
    class ChatModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)

    modules = registry.register(ChatModule)

    assert modules == [UserModule, ChatModule]

    assert isinstance(
        container.resolve(UserService),
        UserService,
    )

    assert isinstance(
        container.resolve(ChatService),
        ChatService,
    )


def test_detect_circular_module_import():

    @Module()
    class UserModule:
        pass

    @Module(imports=[UserModule])
    class ChatModule:
        pass

    # Create a circular relationship:
    # UserModule -> ChatModule -> UserModule
    UserModule.__pynest_module__.imports = (ChatModule,)

    registry = ModuleRegistry(Container())

    with pytest.raises(CircularModuleImportException):
        registry.register(UserModule)


def test_reject_undecorated_module():

    class InvalidModule:
        pass

    registry = ModuleRegistry(Container())

    with pytest.raises(ModuleDefinitionException):
        registry.register(InvalidModule)



def test_module_can_resolve_its_own_provider():

    class UserService:
        pass

    @Module(providers=[UserService])
    class UserModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)

    registry.register(UserModule)

    service = registry.resolve(UserModule, UserService)

    assert isinstance(service, UserService)


def test_module_can_resolve_exported_provider():

    class UserService:
        pass

    class ChatService:
        pass

    @Module(
        providers=[UserService],
        exports=[UserService],
    )
    class UserModule:
        pass

    @Module(
        imports=[UserModule],
        providers=[ChatService],
    )
    class ChatModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)

    registry.register(ChatModule)

    service = registry.resolve(ChatModule, UserService)

    assert isinstance(service, UserService)


def test_module_cannot_resolve_private_provider():

    from pynest.core.exceptions import ModuleVisibilityException

    class UserRepository:
        pass

    @Module(providers=[UserRepository])
    class UserModule:
        pass

    @Module(imports=[UserModule])
    class ChatModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)

    registry.register(ChatModule)

    with pytest.raises(ModuleVisibilityException):
        registry.resolve(ChatModule, UserRepository)


def test_module_cannot_resolve_unrelated_provider():

    from pynest.core.exceptions import ModuleVisibilityException

    class PaymentService:
        pass

    @Module(providers=[PaymentService])
    class PaymentModule:
        pass

    @Module()
    class ChatModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)

    registry.register(PaymentModule)
    registry.register(ChatModule)

    with pytest.raises(ModuleVisibilityException):
        registry.resolve(ChatModule, PaymentService)




def test_constructor_injection_respects_module_visibility():

    from pynest.core.exceptions import ModuleVisibilityException

    class UserRepository:
        pass

    class UserService:
        def __init__(self, repository: UserRepository):
            self.repository = repository

    class ChatService:
        def __init__(self, repository: UserRepository):
            self.repository = repository

    @Module(
        providers=[UserRepository, UserService],
        exports=[UserService],
    )
    class UserModule:
        pass

    @Module(
        imports=[UserModule],
        providers=[ChatService],
    )
    class ChatModule:
        pass

    container = Container()
    registry = ModuleRegistry(container)

    registry.register(ChatModule)

    # UserService can access its private repository
    user_service = registry.resolve(UserModule, UserService)

    assert isinstance(user_service.repository, UserRepository)

    # ChatService must NOT access UserModule's private repository
    with pytest.raises(ModuleVisibilityException):
        registry.resolve(ChatModule, ChatService)



def test_private_dependency_works_inside_own_module():

    class UserRepository:
        pass

    class UserService:
        def __init__(self, repository: UserRepository):
            self.repository = repository

    @Module(
        providers=[UserRepository, UserService],
        exports=[UserService],
    )
    class UserModule:
        pass

    registry = ModuleRegistry(Container())
    registry.register(UserModule)

    service = registry.resolve(UserModule, UserService)

    assert isinstance(service.repository, UserRepository)


import pytest


@pytest.mark.anyio
async def test_async_module_aware_resolution():

    class UserRepository:
        pass

    class UserService:
        def __init__(self, repository: UserRepository):
            self.repository = repository

    @Module(
        providers=[UserRepository, UserService],
        exports=[UserService],
    )
    class UserModule:
        pass

    registry = ModuleRegistry(Container())
    registry.register(UserModule)

    service = await registry.resolve_async(
        UserModule,
        UserService,
    )

    assert isinstance(service.repository, UserRepository)