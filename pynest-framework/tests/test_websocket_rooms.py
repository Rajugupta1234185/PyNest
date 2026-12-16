
import pytest
from fastapi.testclient import TestClient

from pynest import (
    Container,
    Module,
    WebSocketGateway,
    WebSocketGatewayBase,
    SubscribeMessage,
    ConnectedSocket,
    MessageBody,
    create_fastapi_app,
)


@WebSocketGateway("/rooms")
class RoomGateway(WebSocketGatewayBase):

    @SubscribeMessage("join")
    async def join(
        self,
        client=ConnectedSocket(),
        data=MessageBody(),
    ):
        await self.join_room(client, data["room"])

        return {
            "event": "joined",
            "data": {"room": data["room"]},
        }

    @SubscribeMessage("leave")
    async def leave(
        self,
        client=ConnectedSocket(),
        data=MessageBody(),
    ):
        await self.leave_room(client, data["room"])

        return {
            "event": "left",
            "data": {"room": data["room"]},
        }

    @SubscribeMessage("leave_all")
    async def leave_all(self, client=ConnectedSocket()):
        await self.leave_all_rooms(client)

        return {
            "event": "left_all",
            "data": {},
        }

    @SubscribeMessage("send_room")
    async def send_room(
        self,
        client=ConnectedSocket(),
        data=MessageBody(),
    ):
        await self.broadcast_to_room(
            data["room"],
            event="new_message",
            data={"text": data["text"]},
        )

    @SubscribeMessage("send_global")
    async def send_global(
        self,
        client=ConnectedSocket(),
        data=MessageBody(),
    ):
        await self.broadcast_to_all(
            event="announcement",
            data={"text": data["text"]},
        )

    @SubscribeMessage("my_rooms")
    async def my_rooms(self, client=ConnectedSocket()):
        return {
            "event": "my_rooms",
            "data": {
                "rooms": sorted(await self.get_rooms(client)),
            },
        }


@Module(gateways=[RoomGateway])
class RoomModule:
    pass


@pytest.fixture
def client():
    container = Container()

    app = create_fastapi_app(
        container,
        modules=[RoomModule],
    )

    with TestClient(app) as test_client:
        yield test_client


def send_event(websocket, event, data=None):
    """Send an event and receive its handler response."""
    websocket.send_json({
        "event": event,
        "data": data or {},
    })

    return websocket.receive_json()


def send_without_response(websocket, event, data=None):
    """Send an event whose handler does not return a response."""
    websocket.send_json({
        "event": event,
        "data": data or {},
    })


def join(websocket, room):
    response = send_event(
        websocket,
        "join",
        {"room": room},
    )

    assert response == {
        "event": "joined",
        "data": {"room": room},
    }


def test_client_can_join_room(client):
    with client.websocket_connect("/rooms") as websocket:
        join(websocket, "chat")

        response = send_event(websocket, "my_rooms")

        assert response == {
            "event": "my_rooms",
            "data": {"rooms": ["chat"]},
        }


def test_multiple_clients_receive_room_broadcast(client):
    with client.websocket_connect("/rooms") as first:
        with client.websocket_connect("/rooms") as second:
            with client.websocket_connect("/rooms") as third:

                join(first, "chat")
                join(second, "chat")
                join(third, "notifications")

                send_without_response(
                    first,
                    "send_room",
                    {
                        "room": "chat",
                        "text": "Hello room",
                    },
                )

                expected = {
                    "event": "new_message",
                    "data": {"text": "Hello room"},
                }

                assert first.receive_json() == expected
                assert second.receive_json() == expected


def test_client_can_leave_room(client):
    with client.websocket_connect("/rooms") as websocket:
        join(websocket, "chat")

        response = send_event(
            websocket,
            "leave",
            {"room": "chat"},
        )

        assert response == {
            "event": "left",
            "data": {"room": "chat"},
        }

        response = send_event(websocket, "my_rooms")

        assert response["data"]["rooms"] == []


def test_leaving_one_room_preserves_other_memberships(client):
    with client.websocket_connect("/rooms") as websocket:
        join(websocket, "chat")
        join(websocket, "notifications")

        send_event(
            websocket,
            "leave",
            {"room": "chat"},
        )

        response = send_event(websocket, "my_rooms")

        assert response["data"]["rooms"] == ["notifications"]


def test_duplicate_join_does_not_duplicate_membership(client):
    with client.websocket_connect("/rooms") as websocket:
        join(websocket, "chat")
        join(websocket, "chat")

        response = send_event(websocket, "my_rooms")

        assert response["data"]["rooms"] == ["chat"]


def test_client_can_join_multiple_rooms(client):
    with client.websocket_connect("/rooms") as websocket:
        join(websocket, "chat")
        join(websocket, "notifications")

        response = send_event(websocket, "my_rooms")

        assert response["data"]["rooms"] == [
            "chat",
            "notifications",
        ]


def test_leave_all_rooms(client):
    with client.websocket_connect("/rooms") as websocket:
        join(websocket, "chat")
        join(websocket, "notifications")

        response = send_event(websocket, "leave_all")

        assert response == {
            "event": "left_all",
            "data": {},
        }

        response = send_event(websocket, "my_rooms")

        assert response["data"]["rooms"] == []


def test_broadcast_to_all_connected_clients(client):
    with client.websocket_connect("/rooms") as first:
        with client.websocket_connect("/rooms") as second:
            with client.websocket_connect("/rooms") as third:

                send_without_response(
                    first,
                    "send_global",
                    {"text": "Server announcement"},
                )

                expected = {
                    "event": "announcement",
                    "data": {"text": "Server announcement"},
                }

                assert first.receive_json() == expected
                assert second.receive_json() == expected
                assert third.receive_json() == expected


def test_disconnect_automatically_removes_room_membership(client):
    with client.websocket_connect("/rooms") as first:
        with client.websocket_connect("/rooms") as second:

            join(first, "chat")
            join(second, "chat")

        # Second has disconnected. Only first should receive this broadcast.
        send_without_response(
            first,
            "send_room",
            {
                "room": "chat",
                "text": "Still connected",
            },
        )

        assert first.receive_json() == {
            "event": "new_message",
            "data": {"text": "Still connected"},
        }


def test_broadcast_to_empty_room_is_safe(client):
    with client.websocket_connect("/rooms") as websocket:
        send_without_response(
            websocket,
            "send_room",
            {
                "room": "empty-room",
                "text": "Nobody is listening",
            },
        )

        # No broadcast should be received by the sender.
        response = send_event(websocket, "my_rooms")

        assert response["data"]["rooms"] == []


def test_room_membership_is_isolated_between_applications():
    first_container = Container()
    second_container = Container()

    first_app = create_fastapi_app(
        first_container,
        modules=[RoomModule],
    )

    second_app = create_fastapi_app(
        second_container,
        modules=[RoomModule],
    )

    with TestClient(first_app) as first_client:
        with TestClient(second_app) as second_client:

            with first_client.websocket_connect("/rooms") as first:
                with second_client.websocket_connect("/rooms") as second:

                    join(first, "chat")

                    response = send_event(second, "my_rooms")

                    assert response["data"]["rooms"] == []
