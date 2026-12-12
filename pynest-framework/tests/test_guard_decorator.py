
from pynest.decorators.guards import UseGuards


class AuthGuard:
    pass


class AdminGuard:
    pass


def test_use_guards_attaches_guard_metadata():

    @UseGuards(AuthGuard)
    def handler():
        pass

    assert handler.__pynest_guards__ == (AuthGuard,)


def test_use_guards_supports_multiple_guards():

    @UseGuards(AuthGuard, AdminGuard)
    def handler():
        pass

    assert handler.__pynest_guards__ == (
        AuthGuard,
        AdminGuard,
    )


def test_use_guards_can_be_applied_to_controller():

    @UseGuards(AuthGuard)
    class UserController:
        pass

    assert UserController.__pynest_guards__ == (AuthGuard,)


def test_multiple_decorators_preserve_existing_guards():

    @UseGuards(AdminGuard)
    @UseGuards(AuthGuard)
    def handler():
        pass

    assert handler.__pynest_guards__ == (
        AuthGuard,
        AdminGuard,
    )
