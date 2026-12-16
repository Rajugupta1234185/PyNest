
import pytest
from fastapi.testclient import TestClient

from pynest import (
    Container,
    Module,
    WebSocketGateway,
    SubscribeMessage,
    UseGuards,
    ConnectedSocket,
    MessageBody,
    create_fastapi_app,
)
from pynest.core.guards import CanActivate


guard_events = []


class AllowConnectionGuard(CanActivate):

    async def can_activate(self, context):
        client = context.switch_to_websocket().get_client()

        guard_events.append(
            ("connection", client.url.path)
        )

        return True


class DenyMessageGuard(CanActivate):

    def can_activate(self, context):
        websocket_context = context.switch_to_websocket()

        guard_events.append(
            (
                "message",
                websocket_context.get_event(),
                websocket_context.get_data(),
            )
        )

        return False


@WebSocketGateway("/ws-guards")
@UseGuards(AllowConnectionGuard)
class GuardTestGateway:

    @SubscribeMessage("echo")
    async def echo(self, data=MessageBody(), client=ConnectedSocket()):
        return {
            "event": "echo_response",
            "data": data,
        }

    @SubscribeMessage("protected")
    @UseGuards(DenyMessageGuard)
    async def protected(self, data=MessageBody()):
        return {
            "event": "protected_response",
            "data": data,
        }


@Module(
    providers=[
        AllowConnectionGuard,
        DenyMessageGuard,
    ],
    gateways=[GuardTestGateway],
)
class GuardTestModule:
    pass


@pytest.fixture
def client():
    guard_events.clear()

    app = create_fastapi_app(
        Container(),
        modules=[GuardTestModule],
    )

    with TestClient(app) as test_client:
        yield test_client


def test_gateway_guard_runs_when_connection_is_established(client):
    with client.websocket_connect("/ws-guards"):
        assert (
            "connection",
            "/ws-guards",
        ) in guard_events


def test_handler_guard_can_access_websocket_context(client):
    with client.websocket_connect("/ws-guards") as websocket:
        websocket.send_json(
            {
                "event": "protected",
                "data": {"message": "secret"},
            }
        )

        response = websocket.receive_json()

        assert response == {
            "event": "error",
            "data": {
                "message": "Forbidden.",
            },
        }

        assert (
            "message",
            "protected",
            {"message": "secret"},
        ) in guard_events


def test_denied_message_does_not_close_connection(client):
    with client.websocket_connect("/ws-guards") as websocket:
        websocket.send_json(
            {
                "event": "protected",
                "data": {},
            }
        )

        denied = websocket.receive_json()

        assert denied["event"] == "error"

        websocket.send_json(
            {
                "event": "echo",
                "data": {"message": "still connected"},
            }
        )

        response = websocket.receive_json()

        assert response == {
            "event": "echo_response",
            "data": {
                "message": "still connected",
            },
        }
