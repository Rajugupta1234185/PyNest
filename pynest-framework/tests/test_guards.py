
import pytest

from pynest.core.guards import CanActivate


def test_can_activate_is_abstract():

    with pytest.raises(TypeError):
        CanActivate()


def test_guard_implementation():

    class AllowGuard(CanActivate):

        def can_activate(self, context):
            return True

    guard = AllowGuard()

    assert guard.can_activate(None) is True


def test_guard_can_deny_access():

    class DenyGuard(CanActivate):

        def can_activate(self, context):
            return False

    guard = DenyGuard()

    assert guard.can_activate(None) is False
