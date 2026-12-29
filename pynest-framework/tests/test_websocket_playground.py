"""Tests for the optional browser WebSocket Playground."""

import pytest
from fastapi.testclient import TestClient

from pynest import (
    Container,
    MessageBody,
    Module,
    SubscribeMessage,
    WebSocketGateway,
    WebSocketManager,
    WebSocketModule,
    create_fastapi_app,
)
from pynest.core.exceptions import ModuleDefinitionException


@WebSocketGateway("/playground-chat")
class PlaygroundChatGateway:
    secret_configuration = "must-not-be-published"

    def __init__(self, websocket_manager: WebSocketManager):
        self.websocket_manager = websocket_manager

    @SubscribeMessage("send_message")
    async def send_message(self, data=MessageBody()):
        return {"received": data}

    @SubscribeMessage("join_room")
    async def join_room(self, data=MessageBody()):
        return {"joined": data}


@WebSocketGateway("/playground-notifications")
class PlaygroundNotificationsGateway:
    @SubscribeMessage("subscribe")
    async def subscribe(self, data=MessageBody()):
        return data


@Module(
    imports=(WebSocketModule,),
    gateways=(PlaygroundChatGateway,),
)
class PlaygroundChatModule:
    pass


@Module(
    imports=(WebSocketModule,),
    gateways=(PlaygroundChatGateway, PlaygroundNotificationsGateway),
)
class PlaygroundMultiGatewayModule:
    pass


def create_playground_app(*, enabled=True, path="/websocket", gateways=True):
    modules = [PlaygroundChatModule] if gateways else []
    modules.append(
        WebSocketModule.for_root(
            playground=enabled,
            playground_path=path,
        )
    )
    return create_fastapi_app(Container(), modules=modules)


def test_playground_is_disabled_by_default():
    app = create_fastapi_app(Container(), modules=(PlaygroundChatModule,))

    with TestClient(app) as client:
        assert client.get("/websocket/").status_code == 404
        assert client.get("/websocket/api/gateways").status_code == 404


def test_playground_can_be_explicitly_disabled():
    app = create_playground_app(enabled=False)

    with TestClient(app) as client:
        assert client.get("/websocket/").status_code == 404
        assert client.get("/websocket/api/gateways").status_code == 404


def test_enabled_playground_serves_page_metadata_and_static_assets():
    app = create_playground_app()

    with TestClient(app) as client:
        redirect = client.get("/websocket", follow_redirects=False)
        page = client.get("/websocket/")
        metadata = client.get("/websocket/api/gateways")
        script = client.get("/websocket/assets/app.js")
        stylesheet = client.get("/websocket/assets/style.css")

    assert redirect.status_code == 307
    assert redirect.headers["location"] == "/websocket/"
    assert page.status_code == 200
    assert "PyNest WebSocket Playground" in page.text
    assert metadata.json() == {
        "gateways": [
            {
                "path": "/playground-chat",
                "events": ["join_room", "send_message"],
            }
        ]
    }
    assert script.status_code == 200
    assert 'const frame = { event: elements.event.value, data };' in script.text
    assert "JSON.stringify(frame)" in script.text
    assert stylesheet.status_code == 200
    assert "@media (max-width: 760px)" in stylesheet.text
    assert "grid-column: 1;" in stylesheet.text
    assert "grid-column: 2;" in stylesheet.text


def test_custom_path_and_multiple_gateways_are_discovered():
    app = create_fastapi_app(
        Container(),
        modules=(
            PlaygroundMultiGatewayModule,
            WebSocketModule.for_root(
                playground=True,
                playground_path="/internal/tools/ws/",
            ),
        ),
    )

    with TestClient(app) as client:
        page = client.get("/internal/tools/ws/")
        metadata = client.get("/internal/tools/ws/api/gateways")

    assert page.status_code == 200
    assert [gateway["path"] for gateway in metadata.json()["gateways"]] == [
        "/playground-chat",
        "/playground-notifications",
    ]
    assert metadata.json()["gateways"][0]["events"] == [
        "join_room",
        "send_message",
    ]
    assert metadata.json()["gateways"][1]["events"] == ["subscribe"]


def test_metadata_is_cached_and_does_not_expose_gateway_attributes(monkeypatch):
    app = create_playground_app()
    manager = app.state.websocket_gateway_manager

    def unexpected_discovery():
        raise AssertionError("gateway discovery must not run per request")

    monkeypatch.setattr(manager, "_discover_gateways", unexpected_discovery)

    with TestClient(app) as client:
        first = client.get("/websocket/api/gateways").json()
        second = client.get("/websocket/api/gateways").json()

    assert first == second
    assert "must-not-be-published" not in repr(first)
    assert first == {
        "gateways": [
            {
                "path": "/playground-chat",
                "events": ["join_room", "send_message"],
            }
        ]
    }


def test_metadata_is_empty_when_no_gateway_is_registered():
    app = create_playground_app(gateways=False)

    with TestClient(app) as client:
        response = client.get("/websocket/api/gateways")

    assert response.status_code == 200
    assert response.json() == {"gateways": []}


@pytest.mark.parametrize(
    "path",
    ["websocket", "/", "/a//b", "/a/../b", "/a?x=1", "/a#fragment"],
)
def test_invalid_playground_paths_are_rejected(path):
    with pytest.raises(ValueError, match="playground_path"):
        WebSocketModule.for_root(playground=True, playground_path=path)


def test_non_boolean_playground_option_is_rejected():
    with pytest.raises(ValueError, match="playground must be a boolean"):
        WebSocketModule.for_root(playground="yes")


def test_playground_path_cannot_overlap_gateway_path():
    with pytest.raises(ModuleDefinitionException, match="overlaps"):
        create_fastapi_app(
            Container(),
            modules=(
                PlaygroundChatModule,
                WebSocketModule.for_root(
                    playground=True,
                    playground_path="/playground-chat/tools",
                ),
            ),
        ),
