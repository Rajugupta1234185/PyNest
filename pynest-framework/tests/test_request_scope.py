
import pytest

from pynest.core.container import Container
from pynest.core.resolution_context import ResolutionContext
from pynest.core.exceptions import DependencyResolutionException


# -----------------------------------------
# Test providers
# -----------------------------------------

class RequestService:
    pass


class SingletonService:
    pass


class TransientService:
    pass


class UserService:
    pass


class OrderService:
    def __init__(self, user_service: UserService):
        self.user_service = user_service


class NotificationService:
    def __init__(self, user_service: UserService):
        self.user_service = user_service


# -----------------------------------------
# Request scope tests
# -----------------------------------------

def test_request_provider_requires_context():

    container = Container()
    container.register(
        RequestService,
        scope="request",
    )

    with pytest.raises(DependencyResolutionException):
        container.resolve(RequestService)


def test_request_provider_returns_same_instance_within_context():

    container = Container()
    container.register(
        RequestService,
        scope="request",
    )

    context = ResolutionContext()

    first = container.resolve(RequestService, context)
    second = container.resolve(RequestService, context)

    assert first is second


def test_request_provider_returns_different_instances_across_contexts():

    container = Container()
    container.register(
        RequestService,
        scope="request",
    )

    context_a = ResolutionContext()
    context_b = ResolutionContext()

    instance_a = container.resolve(RequestService, context_a)
    instance_b = container.resolve(RequestService, context_b)

    assert instance_a is not instance_b


# -----------------------------------------
# Singleton scope tests
# -----------------------------------------

def test_singleton_is_shared_across_contexts():

    container = Container()
    container.register(
        SingletonService,
        scope="singleton",
    )

    context_a = ResolutionContext()
    context_b = ResolutionContext()

    instance_a = container.resolve(SingletonService, context_a)
    instance_b = container.resolve(SingletonService, context_b)

    assert instance_a is instance_b


# -----------------------------------------
# Transient scope tests
# -----------------------------------------

def test_transient_creates_new_instance_every_time():

    container = Container()
    container.register(
        TransientService,
        scope="transient",
    )

    context = ResolutionContext()

    instance_a = container.resolve(TransientService, context)
    instance_b = container.resolve(TransientService, context)

    assert instance_a is not instance_b


# -----------------------------------------
# Dependency sharing tests
# -----------------------------------------

def test_request_dependency_is_shared_between_services():

    container = Container()

    container.register(
        UserService,
        scope="request",
    )

    container.register(
        OrderService,
        scope="transient",
    )

    container.register(
        NotificationService,
        scope="transient",
    )

    context = ResolutionContext()

    order_service = container.resolve(OrderService, context)
    notification_service = container.resolve(
        NotificationService,
        context,
    )

    assert (
        order_service.user_service
        is notification_service.user_service
    )


# -----------------------------------------
# Context isolation tests
# -----------------------------------------

def test_request_contexts_are_isolated():

    container = Container()

    container.register(
        UserService,
        scope="request",
    )

    context_a = ResolutionContext()
    context_b = ResolutionContext()

    user_a = container.resolve(UserService, context_a)
    user_b = container.resolve(UserService, context_b)

    assert user_a is not user_b


# -----------------------------------------
# Context cleanup tests
# -----------------------------------------

def test_context_clear_removes_cached_instances():

    container = Container()

    container.register(
        RequestService,
        scope="request",
    )

    context = ResolutionContext()

    first = container.resolve(RequestService, context)

    context.clear()

    # Context should now be empty.
    assert context.created_instances == ()

    second = container.resolve(RequestService, context)

    assert first is not second

    # The new instance should now be tracked.
    assert len(context.created_instances) == 1
    assert context.created_instances[0] is second