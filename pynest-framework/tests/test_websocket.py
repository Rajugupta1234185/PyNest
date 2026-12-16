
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


events = []


@WebSocketGateway("/chat")
class ChatGateway:

    async def handle_connection(self, client):
        events.append(("connected", client))

    async def handle_disconnect(self, client):
        events.append(("disconnected", client))

    @SubscribeMessage("send_message")
    async def handle_message(
        self,
        data=MessageBody(),
        client=ConnectedSocket(),
    ):
        return {
            "event": "message_received",
            "data": data,
        }


@Module(gateways=[ChatGateway])
class ChatModule:
    pass


@pytest.fixture
def client():
    events.clear()

    container = Container()
    app = create_fastapi_app(
        container,
        modules=[ChatModule],
    )

    with TestClient(app) as test_client:
        yield test_client


def test_gateway_connection_and_disconnection(client):
    with client.websocket_connect("/chat"):
        assert len(events) == 1
        assert events[0][0] == "connected"

    assert len(events) == 2
    assert events[1][0] == "disconnected"


def test_gateway_dispatches_subscribed_message(client):
    with client.websocket_connect("/chat") as websocket:
        websocket.send_json({
            "event": "send_message",
            "data": {
                "text": "Hello PyNest",
            },
        })

        response = websocket.receive_json()

        assert response == {
            "event": "message_received",
            "data": {
                "text": "Hello PyNest",
            },
        }


def test_message_body_injection(client):
    with client.websocket_connect("/chat") as websocket:
        payload = {
            "text": "Testing MessageBody",
            "sender": "Raju",
        }

        websocket.send_json({
            "event": "send_message",
            "data": payload,
        })

        response = websocket.receive_json()

        assert response["data"] == payload


def test_connected_socket_injection(client):
    with client.websocket_connect("/chat") as websocket:
        connected_client = events[0][1]

        assert connected_client is not None


def test_multiple_websocket_connections(client):
    with client.websocket_connect("/chat"):
        with client.websocket_connect("/chat"):
            connected_events = [
                event for event in events
                if event[0] == "connected"
            ]

            assert len(connected_events) == 2

        disconnected_events = [
            event for event in events
            if event[0] == "disconnected"
        ]

        assert len(disconnected_events) == 1

    disconnected_events = [
        event for event in events
        if event[0] == "disconnected"
    ]

    assert len(disconnected_events) == 2


def test_gateway_can_handle_multiple_messages(client):
    with client.websocket_connect("/chat") as websocket:
        for message in ("First", "Second", "Third"):
            websocket.send_json({
                "event": "send_message",
                "data": {"text": message},
            })

            response = websocket.receive_json()

            assert response == {
                "event": "message_received",
                "data": {"text": message},
            }
