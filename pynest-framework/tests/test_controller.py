from pynest.decorators.controller import Controller


def test_controller_metadata():

    @Controller("/users")
    class UserController:
        pass

    metadata = UserController.__pynest_controller__

    assert metadata.prefix == "/users"