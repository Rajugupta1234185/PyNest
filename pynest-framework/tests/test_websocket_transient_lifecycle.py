
import itertools

import pytest
from fastapi.testclient import TestClient

from pynest import (
    Container,
    Module,
    WebSocketGateway,
    SubscribeMessage,
    MessageBody,
    create_fastapi_app,
)


_instance_ids = itertools.count(1)

initialized_instances = []
destroyed_instances = []


class TransientLifecycleService:

    def __init__(self):
        self.instance_id = next(_instance_ids)

    async def on_init(self):
        initialized_instances.append(self.instance_id)

    async def on_destroy(self):
        destroyed_instances.append(self.instance_id)


@WebSocketGateway("/transient-lifecycle")
class TransientLifecycleGateway:

    @SubscribeMessage("inspect")
    async def inspect(
        self,
        first: TransientLifecycleService,
        second: TransientLifecycleService,
        data=MessageBody(),
    ):
        return {
            "first_id": first.instance_id,
            "second_id": second.instance_id,
            "data": data,
        }


@Module(
    providers=[
        {
            "provide": TransientLifecycleService,
            "use_class": TransientLifecycleService,
            "scope": "transient",
        },
    ],
    gateways=[TransientLifecycleGateway],
)
class TransientLifecycleModule:
    pass


@pytest.fixture
def client():
    initialized_instances.clear()
    destroyed_instances.clear()

    container = Container()

    app = create_fastapi_app(
        container,
        modules=[TransientLifecycleModule],
    )

    with TestClient(app) as test_client:
        yield test_client


def send_message(websocket, message="test"):
    websocket.send_json({
        "event": "inspect",
        "data": {"message": message},
    })

    return websocket.receive_json()


def test_transient_dependencies_are_different_instances(client):
    with client.websocket_connect("/transient-lifecycle") as websocket:
        response = send_message(websocket)

        assert (
            response["data"]["first_id"]
            != response["data"]["second_id"]
        )


def test_transient_dependencies_initialize_on_resolution(client):
    with client.websocket_connect("/transient-lifecycle") as websocket:
        response = send_message(websocket)

        first_id = response["data"]["first_id"]
        second_id = response["data"]["second_id"]

        assert first_id in initialized_instances
        assert second_id in initialized_instances

        assert initialized_instances.count(first_id) == 1
        assert initialized_instances.count(second_id) == 1


def test_transient_dependencies_are_not_destroyed_before_disconnect(client):
    with client.websocket_connect("/transient-lifecycle") as websocket:
        response = send_message(websocket)

        first_id = response["data"]["first_id"]
        second_id = response["data"]["second_id"]

        assert first_id not in destroyed_instances
        assert second_id not in destroyed_instances

    assert first_id in destroyed_instances
    assert second_id in destroyed_instances


def test_each_message_gets_new_transient_instances(client):
    with client.websocket_connect("/transient-lifecycle") as websocket:
        first = send_message(websocket, "first")
        second = send_message(websocket, "second")

        first_ids = {
            first["data"]["first_id"],
            first["data"]["second_id"],
        }

        second_ids = {
            second["data"]["first_id"],
            second["data"]["second_id"],
        }

        assert first_ids.isdisjoint(second_ids)

        assert len(initialized_instances) == 4

    assert len(destroyed_instances) == 4
    assert set(destroyed_instances) == set(initialized_instances)


def test_transient_lifecycle_is_isolated_between_connections(client):
    with client.websocket_connect("/transient-lifecycle") as first:
        first_response = send_message(first, "first")

        first_ids = {
            first_response["data"]["first_id"],
            first_response["data"]["second_id"],
        }

    assert first_ids.issubset(set(destroyed_instances))

    with client.websocket_connect("/transient-lifecycle") as second:
        second_response = send_message(second, "second")

        second_ids = {
            second_response["data"]["first_id"],
            second_response["data"]["second_id"],
        }

        assert first_ids.isdisjoint(second_ids)

        assert second_ids.isdisjoint(set(destroyed_instances))

    assert first_ids.union(second_ids).issubset(
        set(destroyed_instances)
    )
