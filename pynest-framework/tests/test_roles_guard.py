
from types import SimpleNamespace

from pynest.core.execution_context import ExecutionContext
from pynest.core.roles_guard import RolesGuard


def create_context(required_roles, user=None):

    class UserController:
        def dashboard(self):
            pass

    UserController.dashboard.__pynest_metadata__ = {
        "roles": required_roles
    }

    request = SimpleNamespace(
        state=SimpleNamespace(user=user)
    )

    return ExecutionContext(
        controller_class=UserController,
        handler=UserController.dashboard,
        request=request,
    )


def test_admin_can_access_admin_route():

    user = SimpleNamespace(
        roles=["admin"]
    )

    context = create_context(["admin"], user)

    guard = RolesGuard()

    assert guard.can_activate(context) is True


def test_normal_user_cannot_access_admin_route():

    user = SimpleNamespace(
        roles=["user"]
    )

    context = create_context(["admin"], user)

    guard = RolesGuard()

    assert guard.can_activate(context) is False


def test_user_with_multiple_roles():

    user = SimpleNamespace(
        roles=["user", "moderator"]
    )

    context = create_context(
        ["admin", "moderator"],
        user,
    )

    guard = RolesGuard()

    assert guard.can_activate(context) is True


def test_missing_user_is_denied():

    context = create_context(
        ["admin"],
        user=None,
    )

    guard = RolesGuard()

    assert guard.can_activate(context) is False


def test_no_required_roles_allows_access():

    context = create_context([])

    guard = RolesGuard()

    assert guard.can_activate(context) is True
