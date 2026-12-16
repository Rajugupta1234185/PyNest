
import pytest

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from pynest import Container, Module, WebSocketGateway, create_fastapi_app
from pynest.core.exception_filter import ExceptionFilter


# --------------------------------------------------
# Shared state
# --------------------------------------------------


class LifecycleState:
    connection_calls = []
    disconnect_calls = []


@pytest.fixture(autouse=True)
def reset_lifecycle_state():
    LifecycleState.connection_calls.clear()
    LifecycleState.disconnect_calls.clear()
    yield
    LifecycleState.connection_calls.clear()
    LifecycleState.disconnect_calls.clear()


# --------------------------------------------------
# Exception filters
# --------------------------------------------------


class ConnectionLifecycleFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "event": "connection_lifecycle_error",
            "data": {
                "message": str(exception),
            },
        }


class DisconnectLifecycleFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "event": "disconnect_lifecycle_error",
            "data": {
                "message": str(exception),
            },
        }


ConnectionLifecycleFilter.__pynest_catch_exceptions__ = (ValueError,)
DisconnectLifecycleFilter.__pynest_catch_exceptions__ = (ValueError,)


# --------------------------------------------------
# Scenario 1: Connection exception handled
# --------------------------------------------------


@WebSocketGateway("/ws-lifecycle-connection")
class ConnectionExceptionGateway:

    async def handle_connection(self, websocket):
        LifecycleState.connection_calls.append("connected")
        raise ValueError("Connection initialization failed")

    async def handle_disconnect(self, websocket):
        LifecycleState.disconnect_calls.append("disconnected")


ConnectionExceptionGateway.handle_connection.__pynest_filters__ = (
    ConnectionLifecycleFilter,
)


@Module(
    providers=[
        ConnectionLifecycleFilter,
    ],
    gateways=[
        ConnectionExceptionGateway,
    ],
)
class ConnectionExceptionModule:
    pass


def test_connection_exception_is_handled_and_connection_remains_open():

    app = create_fastapi_app(
        Container(),
        modules=[ConnectionExceptionModule],
    )

    with TestClient(app) as client:
        with client.websocket_connect(
            "/ws-lifecycle-connection"
        ) as websocket:

            response = websocket.receive_json()

            assert response == {
                "event": "connection_lifecycle_error",
                "data": {
                    "message": "Connection initialization failed",
                },
            }

    assert LifecycleState.connection_calls == ["connected"]
    assert LifecycleState.disconnect_calls == ["disconnected"]


# --------------------------------------------------
# Scenario 2: Connection exception is unhandled
# --------------------------------------------------


@WebSocketGateway("/ws-lifecycle-unhandled")
class UnhandledConnectionGateway:

    async def handle_connection(self, websocket):
        LifecycleState.connection_calls.append("connected")
        raise RuntimeError("Unhandled connection failure")

    async def handle_disconnect(self, websocket):
        LifecycleState.disconnect_calls.append("disconnected")


@Module(
    gateways=[
        UnhandledConnectionGateway,
    ],
)
class UnhandledConnectionModule:
    pass


def test_unhandled_connection_exception_closes_with_1011():

    app = create_fastapi_app(
        Container(),
        modules=[UnhandledConnectionModule],
    )

    with TestClient(app) as client:
        with client.websocket_connect(
            "/ws-lifecycle-unhandled"
        ) as websocket:

            with pytest.raises(WebSocketDisconnect) as exc:
                websocket.receive_json()

            assert exc.value.code == 1011

    assert LifecycleState.connection_calls == ["connected"]
    assert LifecycleState.disconnect_calls == ["disconnected"]


# --------------------------------------------------
# Scenario 3: Disconnect exception is handled
# --------------------------------------------------


@WebSocketGateway("/ws-lifecycle-disconnect")
class DisconnectExceptionGateway:

    async def handle_connection(self, websocket):
        LifecycleState.connection_calls.append("connected")

    async def handle_disconnect(self, websocket):
        LifecycleState.disconnect_calls.append("disconnected")
        raise ValueError("Disconnect cleanup failed")


DisconnectExceptionGateway.handle_disconnect.__pynest_filters__ = (
    DisconnectLifecycleFilter,
)


@Module(
    providers=[
        DisconnectLifecycleFilter,
    ],
    gateways=[
        DisconnectExceptionGateway,
    ],
)
class DisconnectExceptionModule:
    pass


def test_disconnect_exception_is_handled_without_sending_response():

    app = create_fastapi_app(
        Container(),
        modules=[DisconnectExceptionModule],
    )

    with TestClient(app) as client:
        with client.websocket_connect(
            "/ws-lifecycle-disconnect"
        ):
            pass

    assert LifecycleState.connection_calls == ["connected"]
    assert LifecycleState.disconnect_calls == ["disconnected"]
