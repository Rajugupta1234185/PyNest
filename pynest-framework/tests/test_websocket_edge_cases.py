
import pytest
from fastapi.testclient import TestClient

from pynest import (
    Container,
    Module,
    WebSocketGateway,
    SubscribeMessage,
    ConnectedSocket,
    MessageBody,
    create_fastapi_app,
)


lifecycle_events = []


@WebSocketGateway("/ws-edge")
class EdgeCaseGateway:

    connected_sockets = []
    handler_sockets = []

    def on_init(self):
        lifecycle_events.append("initialized")

    def on_destroy(self):
        lifecycle_events.append("destroyed")

    async def handle_connection(self, client):
        lifecycle_events.append("connected")
        type(self).connected_sockets.append(client)

    async def handle_disconnect(self, client):
        lifecycle_events.append("disconnected")

    @SubscribeMessage("echo")
    async def echo(
        self,
        data=MessageBody(),
        client=ConnectedSocket(),
    ):
        type(self).handler_sockets.append(client)

        return {
            "event": "echo_response",
            "data": data,
        }

    @SubscribeMessage("fail")
    async def fail(
        self,
        data=MessageBody(),
        client=ConnectedSocket(),
    ):
        raise RuntimeError("Intentional handler failure")


@Module(gateways=[EdgeCaseGateway])
class EdgeCaseModule:
    pass


@pytest.fixture
def client():
    lifecycle_events.clear()
    EdgeCaseGateway.connected_sockets = []
    EdgeCaseGateway.handler_sockets = []

    app = create_fastapi_app(
        Container(),
        modules=[EdgeCaseModule],
    )

    with TestClient(app) as test_client:
        yield test_client


def test_gateway_initializes_and_shuts_down(client):
    assert "initialized" in lifecycle_events
    assert "destroyed" not in lifecycle_events


def test_connection_lifecycle(client):
    with client.websocket_connect("/ws-edge"):
        assert "connected" in lifecycle_events

    assert "disconnected" in lifecycle_events


def test_connected_socket_is_injected_into_handler(client):
    with client.websocket_connect("/ws-edge") as websocket:
        websocket.send_json({
            "event": "echo",
            "data": {"message": "hello"},
        })

        response = websocket.receive_json()

        assert response["event"] == "echo_response"

        assert (
            EdgeCaseGateway.connected_sockets[-1]
            is EdgeCaseGateway.handler_sockets[-1]
        )


@pytest.mark.parametrize(
    "raw_message, expected_error",
    [
        (
            "not-json",
            "Invalid JSON message.",
        ),
        (
            "[]",
            "Message must be a JSON object.",
        ),
        (
            '{"data": {"message": "hello"}}',
            "Message must contain a non-empty string event.",
        ),
        (
            '{"event": ""}',
            "Message must contain a non-empty string event.",
        ),
        (
            '{"event": 123}',
            "Message must contain a non-empty string event.",
        ),
    ],
)
def test_invalid_messages_return_error_without_closing_connection(
    client,
    raw_message,
    expected_error,
):
    with client.websocket_connect("/ws-edge") as websocket:
        websocket.send_text(raw_message)

        response = websocket.receive_json()

        assert response == {
            "event": "error",
            "data": {
                "message": expected_error,
            },
        }

        websocket.send_json({
            "event": "echo",
            "data": {"message": "still connected"},
        })

        response = websocket.receive_json()

        assert response == {
            "event": "echo_response",
            "data": {"message": "still connected"},
        }


def test_unknown_event_returns_error_without_closing_connection(client):
    with client.websocket_connect("/ws-edge") as websocket:
        websocket.send_json({
            "event": "unknown_event",
            "data": {},
        })

        response = websocket.receive_json()

        assert response == {
            "event": "error",
            "data": {
                "message": "Unsupported event: unknown_event.",
            },
        }

        websocket.send_json({
            "event": "echo",
            "data": {"message": "recovered"},
        })

        response = websocket.receive_json()

        assert response["event"] == "echo_response"


def test_handler_exception_returns_error_without_closing_connection(client):
    with client.websocket_connect("/ws-edge") as websocket:
        websocket.send_json({
            "event": "fail",
            "data": {},
        })

        response = websocket.receive_json()

        assert response == {
            "event": "error",
            "data": {
                "message": (
                    "An error occurred while handling the event."
                ),
            },
        }

        websocket.send_json({
            "event": "echo",
            "data": {"message": "connection survived"},
        })

        response = websocket.receive_json()

        assert response["event"] == "echo_response"


def test_json_null_data_is_supported(client):
    with client.websocket_connect("/ws-edge") as websocket:
        websocket.send_json({
            "event": "echo",
            "data": None,
        })

        response = websocket.receive_json()

        assert response == {
            "event": "echo_response",
            "data": None,
        }


def test_non_object_data_is_passed_to_message_body(client):
    with client.websocket_connect("/ws-edge") as websocket:
        websocket.send_json({
            "event": "echo",
            "data": ["one", "two"],
        })

        response = websocket.receive_json()

        assert response == {
            "event": "echo_response",
            "data": ["one", "two"],
        }


def test_multiple_connections_have_independent_socket_objects(client):
    with client.websocket_connect("/ws-edge"):
        first_socket = EdgeCaseGateway.connected_sockets[-1]

        with client.websocket_connect("/ws-edge"):
            second_socket = EdgeCaseGateway.connected_sockets[-1]

            assert first_socket is not second_socket


def test_gateway_shutdown_hook_runs_when_client_closes():
    lifecycle_events.clear()

    app = create_fastapi_app(
        Container(),
        modules=[EdgeCaseModule],
    )

    with TestClient(app):
        assert "initialized" in lifecycle_events

    assert lifecycle_events[-1] == "destroyed"
