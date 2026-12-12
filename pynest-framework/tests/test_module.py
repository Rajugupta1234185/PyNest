
from pynest import Module

def test_module_metadata():

    class UserService:
        pass

    class UserController:
        pass

    @Module(
        providers=[UserService],
        controllers=[UserController],
        exports=[UserService],
    )
    class UserModule:
        pass

    metadata = UserModule.__pynest_module__

    assert UserService in metadata.providers
    assert UserController in metadata.controllers
    assert UserService in metadata.exports


def test_module_imports():

    class UserModule:
        pass

    @Module(imports=[UserModule])
    class ChatModule:
        pass

    metadata = ChatModule.__pynest_module__

    assert UserModule in metadata.imports
