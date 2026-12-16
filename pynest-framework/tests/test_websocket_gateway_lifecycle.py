import pytest
from fastapi.testclient import TestClient

from pynest import (
    Container,
    Module,
    WebSocketGateway,
    create_fastapi_app,
)


# --------------------------------------------------
# Shared lifecycle state
# --------------------------------------------------


class GatewayLifecycleState:
    events = []


# --------------------------------------------------
# Gateway 1: Async lifecycle hooks
# --------------------------------------------------


@WebSocketGateway("/ws-lifecycle-first")
class FirstLifecycleGateway:

    async def on_init(self):
        GatewayLifecycleState.events.append("first_init")

    async def on_destroy(self):
        GatewayLifecycleState.events.append("first_destroy")


# --------------------------------------------------
# Gateway 2: Async lifecycle hooks
# --------------------------------------------------


@WebSocketGateway("/ws-lifecycle-second")
class SecondLifecycleGateway:

    async def on_init(self):
        GatewayLifecycleState.events.append("second_init")

    async def on_destroy(self):
        GatewayLifecycleState.events.append("second_destroy")


# --------------------------------------------------
# Gateway 3: Synchronous lifecycle hooks
# --------------------------------------------------


@WebSocketGateway("/ws-lifecycle-sync")
class SyncLifecycleGateway:

    def on_init(self):
        GatewayLifecycleState.events.append("sync_init")

    def on_destroy(self):
        GatewayLifecycleState.events.append("sync_destroy")


# --------------------------------------------------
# Module
# --------------------------------------------------


@Module(
    gateways=[
        FirstLifecycleGateway,
        SecondLifecycleGateway,
        SyncLifecycleGateway,
    ],
)
class GatewayLifecycleModule:
    pass


# --------------------------------------------------
# Fixtures
# --------------------------------------------------


def setup_function():
    GatewayLifecycleState.events.clear()


# --------------------------------------------------
# Tests
# --------------------------------------------------


def test_gateway_on_init_runs_during_application_startup():

    app = create_fastapi_app(
        Container(),
        modules=[GatewayLifecycleModule],
    )

    with TestClient(app):
        assert GatewayLifecycleState.events == [
            "first_init",
            "second_init",
            "sync_init",
        ]


def test_gateway_on_destroy_runs_during_application_shutdown():

    app = create_fastapi_app(
        Container(),
        modules=[GatewayLifecycleModule],
    )

    with TestClient(app):
        pass

    assert GatewayLifecycleState.events == [
        "first_init",
        "second_init",
        "sync_init",
        "sync_destroy",
        "second_destroy",
        "first_destroy",
    ]


def test_gateway_lifecycle_hooks_run_exactly_once():

    app = create_fastapi_app(
        Container(),
        modules=[GatewayLifecycleModule],
    )

    with TestClient(app):
        assert GatewayLifecycleState.events.count(
            "first_init"
        ) == 1

        assert GatewayLifecycleState.events.count(
            "second_init"
        ) == 1

        assert GatewayLifecycleState.events.count(
            "sync_init"
        ) == 1

    assert GatewayLifecycleState.events.count(
        "first_destroy"
    ) == 1

    assert GatewayLifecycleState.events.count(
        "second_destroy"
    ) == 1

    assert GatewayLifecycleState.events.count(
        "sync_destroy"
    ) == 1


def test_gateway_initialization_and_shutdown_order():

    app = create_fastapi_app(
        Container(),
        modules=[GatewayLifecycleModule],
    )

    with TestClient(app):
        initialization_events = list(
            GatewayLifecycleState.events
        )

    shutdown_events = GatewayLifecycleState.events[3:]

    assert initialization_events == [
        "first_init",
        "second_init",
        "sync_init",
    ]

    assert shutdown_events == [
        "sync_destroy",
        "second_destroy",
        "first_destroy",
    ]


def test_gateway_instances_are_available_during_application_lifecycle():

    app = create_fastapi_app(
        Container(),
        modules=[GatewayLifecycleModule],
    )

    with TestClient(app):

        manager = app.state.websocket_gateway_manager

        assert manager is not None

        assert FirstLifecycleGateway in manager._instances
        assert SecondLifecycleGateway in manager._instances
        assert SyncLifecycleGateway in manager._instances

    assert manager._instances == {}



# --------------------------------------------------
# Lifecycle failure handling
# --------------------------------------------------


class FailingLifecycleState:
    events = []


@WebSocketGateway("/ws-init-failure-first")
class InitFailureFirstGateway:

    async def on_init(self):
        FailingLifecycleState.events.append("first_init")

    async def on_destroy(self):
        FailingLifecycleState.events.append("first_destroy")


@WebSocketGateway("/ws-init-failure-second")
class InitFailureSecondGateway:

    async def on_init(self):
        FailingLifecycleState.events.append("second_init")
        raise RuntimeError("Second gateway initialization failed")

    async def on_destroy(self):
        FailingLifecycleState.events.append("second_destroy")


@Module(
    gateways=[
        InitFailureFirstGateway,
        InitFailureSecondGateway,
    ],
)
class InitFailureModule:
    pass


def test_gateway_initialization_failure_propagates():

    FailingLifecycleState.events.clear()

    app = create_fastapi_app(
        Container(),
        modules=[InitFailureModule],
    )

    with pytest.raises(
        RuntimeError,
        match="Second gateway initialization failed",
    ):
        with TestClient(app):
            pass

    assert "first_init" in FailingLifecycleState.events
    assert "second_init" in FailingLifecycleState.events


def test_gateway_initialization_failure_cleans_up_previous_gateways():

    FailingLifecycleState.events.clear()

    app = create_fastapi_app(
        Container(),
        modules=[InitFailureModule],
    )

    with pytest.raises(RuntimeError):
        with TestClient(app):
            pass

    assert "first_init" in FailingLifecycleState.events

    # The successfully initialized first gateway should be cleaned up.
    assert "first_destroy" in FailingLifecycleState.events


# --------------------------------------------------
# Shutdown failure handling
# --------------------------------------------------


class ShutdownFailureState:
    events = []


@WebSocketGateway("/ws-shutdown-failure-first")
class ShutdownFailureFirstGateway:

    async def on_init(self):
        ShutdownFailureState.events.append("first_init")

    async def on_destroy(self):
        ShutdownFailureState.events.append("first_destroy")
        raise RuntimeError("First gateway shutdown failed")


@WebSocketGateway("/ws-shutdown-failure-second")
class ShutdownFailureSecondGateway:

    async def on_init(self):
        ShutdownFailureState.events.append("second_init")

    async def on_destroy(self):
        ShutdownFailureState.events.append("second_destroy")


@Module(
    gateways=[
        ShutdownFailureFirstGateway,
        ShutdownFailureSecondGateway,
    ],
)
class ShutdownFailureModule:
    pass


def test_gateway_shutdown_failure_propagates():

    ShutdownFailureState.events.clear()

    app = create_fastapi_app(
        Container(),
        modules=[ShutdownFailureModule],
    )

    with pytest.raises(
        RuntimeError,
        match="First gateway shutdown failed",
    ):
        with TestClient(app):
            pass

    assert "first_destroy" in ShutdownFailureState.events


def test_one_gateway_shutdown_failure_does_not_skip_other_gateways():

    ShutdownFailureState.events.clear()

    app = create_fastapi_app(
        Container(),
        modules=[ShutdownFailureModule],
    )

    with pytest.raises(RuntimeError):
        with TestClient(app):
            pass

    # Shutdown is expected to proceed in reverse registration order.
    assert "second_destroy" in ShutdownFailureState.events
    assert "first_destroy" in ShutdownFailureState.events
