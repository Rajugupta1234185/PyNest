
from pynest.core.execution_context import ExecutionContext


def test_get_handler_metadata():

    class UserController:
        def profile(self):
            pass

    UserController.profile.__pynest_metadata__ = {
        "roles": ["admin"]
    }

    context = ExecutionContext(
        controller_class=UserController,
        handler=UserController.profile,
    )

    assert context.get_metadata("roles") == ["admin"]


def test_get_controller_metadata():

    class UserController:
        def profile(self):
            pass

    UserController.__pynest_metadata__ = {
        "roles": ["user"]
    }

    context = ExecutionContext(
        controller_class=UserController,
        handler=UserController.profile,
    )

    assert context.get_metadata("roles") == ["user"]


def test_handler_metadata_overrides_controller_metadata():

    class UserController:
        def profile(self):
            pass

    UserController.__pynest_metadata__ = {
        "roles": ["user"]
    }

    UserController.profile.__pynest_metadata__ = {
        "roles": ["admin"]
    }

    context = ExecutionContext(
        controller_class=UserController,
        handler=UserController.profile,
    )

    assert context.get_metadata("roles") == ["admin"]


def test_get_metadata_default():

    class UserController:
        def profile(self):
            pass

    context = ExecutionContext(
        controller_class=UserController,
        handler=UserController.profile,
    )

    assert context.get_metadata("roles", []) == []
