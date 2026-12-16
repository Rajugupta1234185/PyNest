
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

request_initialized = []
request_destroyed = []


class SingletonService:

    def __init__(self):
        self.instance_id = next(_instance_ids)


class RequestScopedService:

    def __init__(self):
        self.instance_id = next(_instance_ids)

    async def on_init(self):
        request_initialized.append(self.instance_id)

    async def on_destroy(self):
        request_destroyed.append(self.instance_id)


class TransientService:

    def __init__(self):
        self.instance_id = next(_instance_ids)


@WebSocketGateway("/scopes")
class ScopeGateway:

    @SubscribeMessage("inspect")
    async def inspect_scopes(
        self,
        request_service: RequestScopedService,
        singleton_service: SingletonService,
        transient_service: TransientService,
        data=MessageBody(),
    ):
        return {
            "request_id": request_service.instance_id,
            "singleton_id": singleton_service.instance_id,
            "transient_id": transient_service.instance_id,
            "data": data,
        }


@Module(
    providers=[
        SingletonService,
        {
            "provide": RequestScopedService,
            "use_class": RequestScopedService,
            "scope": "request",
        },
        {
            "provide": TransientService,
            "use_class": TransientService,
            "scope": "transient",
        },
    ],
    gateways=[ScopeGateway],
)
class ScopeModule:
    pass


@pytest.fixture
def client():
    request_initialized.clear()
    request_destroyed.clear()

    container = Container()

    app = create_fastapi_app(
        container,
        modules=[ScopeModule],
    )

    with TestClient(app) as test_client:
        yield test_client


def send_inspect_message(websocket, text):
    websocket.send_json({
        "event": "inspect",
        "data": {"text": text},
    })

    return websocket.receive_json()


def test_singleton_is_shared_across_connections(client):
    with client.websocket_connect("/scopes") as first:
        first_response = send_inspect_message(
            first,
            "first connection",
        )

    with client.websocket_connect("/scopes") as second:
        second_response = send_inspect_message(
            second,
            "second connection",
        )

    assert (
        first_response["data"]["singleton_id"]
        == second_response["data"]["singleton_id"]
    )


def test_request_scope_is_reused_within_connection(client):
    with client.websocket_connect("/scopes") as websocket:
        first = send_inspect_message(websocket, "first")
        second = send_inspect_message(websocket, "second")

        assert (
            first["data"]["request_id"]
            == second["data"]["request_id"]
        )


def test_request_scope_is_isolated_between_connections(client):
    with client.websocket_connect("/scopes") as first:
        first_response = send_inspect_message(first, "first")

    with client.websocket_connect("/scopes") as second:
        second_response = send_inspect_message(second, "second")

    assert (
        first_response["data"]["request_id"]
        != second_response["data"]["request_id"]
    )


def test_transient_scope_creates_new_instance_per_resolution(client):
    with client.websocket_connect("/scopes") as websocket:
        first = send_inspect_message(websocket, "first")
        second = send_inspect_message(websocket, "second")

    assert (
        first["data"]["transient_id"]
        != second["data"]["transient_id"]
    )


def test_request_scope_lifecycle_runs_on_connection_close(client):
    with client.websocket_connect("/scopes") as websocket:
        response = send_inspect_message(websocket, "lifecycle")
        request_id = response["data"]["request_id"]

        assert request_id in request_initialized
        assert request_id not in request_destroyed

    assert request_id in request_destroyed


def test_each_connection_gets_its_own_request_scope_lifecycle(client):
    with client.websocket_connect("/scopes") as first:
        first_response = send_inspect_message(first, "first")
        first_id = first_response["data"]["request_id"]

    with client.websocket_connect("/scopes") as second:
        second_response = send_inspect_message(second, "second")
        second_id = second_response["data"]["request_id"]

    assert first_id != second_id

    assert first_id in request_initialized
    assert second_id in request_initialized

    assert first_id in request_destroyed
    assert second_id in request_destroyed


def test_request_scoped_instance_is_initialized_and_destroyed_once(client):
    with client.websocket_connect("/scopes") as websocket:
        first = send_inspect_message(websocket, "first")
        second = send_inspect_message(websocket, "second")

        request_id = first["data"]["request_id"]

        assert second["data"]["request_id"] == request_id

    assert request_initialized.count(request_id) == 1
    assert request_destroyed.count(request_id) == 1
