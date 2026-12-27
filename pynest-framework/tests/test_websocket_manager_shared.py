import asyncio

from fastapi.testclient import TestClient

from pynest import (
    Container,
    Controller,
    Get,
    Module,
    SubscribeMessage,
    WebSocketGateway,
    WebSocketManager,
    WebSocketModule,
    create_fastapi_app,
)


class FakeSocket:
    def __init__(self):
        self.messages = []

    async def send_json(self, message):
        self.messages.append(message)


def test_manager_tracks_multiple_connections_for_one_user():
    async def scenario():
        manager = WebSocketManager()
        first, second = FakeSocket(), FakeSocket()
        first_id = await manager.register_connection(
            first, user_id="u-1", namespace="/chat"
        )
        second_id = await manager.register_connection(
            second, user_id="u-1", namespace="/notifications"
        )

        assert first_id != second_id
        assert manager.connection_count == 2
        assert await manager.is_user_online("u-1")
        assert await manager.user_connection_count("u-1") == 2
        assert await manager.emit_to_user(
            "u-1", "notice", {"ok": True}
        ) == 2
        assert len(first.messages) == len(second.messages) == 1

        await manager.disconnect(first_id)
        assert manager.connection_count == 1
        assert await manager.user_connection_count("u-1") == 1
        await manager.disconnect(second)
        assert not await manager.is_user_online("u-1")

    asyncio.run(scenario())


def test_manager_scopes_rooms_by_namespace_and_cleans_up_disconnects():
    async def scenario():
        manager = WebSocketManager()
        first, second = FakeSocket(), FakeSocket()
        first_id = await manager.register_connection(first, namespace="/chat")
        second_id = await manager.register_connection(second, namespace="/alerts")
        await manager.join_room(first_id, "shared")
        await manager.join_room(second_id, "shared")

        assert await manager.emit_to_room("shared", "event") == 0
        assert await manager.emit_to_room(
            "shared", "event", namespace="/chat"
        ) == 1
        assert len(first.messages) == 1
        assert second.messages == []

        await manager.disconnect(first_id)
        assert await manager.get_room_members(
            "shared", namespace="/chat"
        ) == frozenset()
        assert await manager.emit_to_room(
            "shared", "event", namespace="/alerts"
        ) == 1
        assert len(second.messages) == 1

    asyncio.run(scenario())


gateway_initialized_ids = []


@WebSocketGateway("/provider-gateway")
class ProviderGateway:
    def __init__(self, websocket_manager: WebSocketManager):
        self.instance_id = id(self)
        self.websocket_manager = websocket_manager

    async def on_init(self):
        gateway_initialized_ids.append(self.instance_id)

    @SubscribeMessage("ping")
    async def ping(self):
        return {"event": "pong", "data": self.instance_id}


class GatewayConsumer:
    def __init__(self, gateway: ProviderGateway):
        self.gateway = gateway


@Module(
    imports=(WebSocketModule,),
    providers=(ProviderGateway,),
    exports=(ProviderGateway,),
)
class FeatureModule:
    pass


@Controller("/gateway-di")
class GatewayProbeController:
    def __init__(self, consumer: GatewayConsumer):
        self.consumer = consumer

    @Get("/")
    async def instance(self):
        return {
            "instance_id": self.consumer.gateway.instance_id,
            "manager_id": id(self.consumer.gateway.websocket_manager),
        }


@Module(
    imports=(FeatureModule,),
    providers=(GatewayConsumer,),
    controllers=(GatewayProbeController,),
)
class ConsumerModule:
    pass


def test_provider_gateway_is_shared_with_services_importing_its_module():
    gateway_initialized_ids.clear()
    app = create_fastapi_app(Container(), modules=[ConsumerModule])

    with TestClient(app) as client:
        response = client.get("/gateway-di/")
        assert response.status_code == 200
        gateway_id = response.json()["instance_id"]
        assert response.json()["manager_id"] == id(
            app.state.websocket_gateway_manager.room_manager
        )
        assert gateway_initialized_ids == [gateway_id]

        with client.websocket_connect("/provider-gateway") as websocket:
            websocket.send_json({"event": "ping"})
            message = websocket.receive_json()
            assert message["data"] == gateway_id

    assert gateway_initialized_ids == [gateway_id]


transient_gateway_lifecycle = []


@WebSocketGateway("/transient-provider-gateway")
class TransientProviderGateway:
    async def on_init(self):
        transient_gateway_lifecycle.append("init")

    async def on_destroy(self):
        transient_gateway_lifecycle.append("destroy")


@Module(
    imports=(WebSocketModule,),
    providers=({
        "provide": TransientProviderGateway,
        "use_class": TransientProviderGateway,
        "scope": "transient",
    },),
)
class TransientProviderGatewayModule:
    pass


def test_transient_provider_gateway_lifecycle_is_container_managed():
    transient_gateway_lifecycle.clear()
    app = create_fastapi_app(
        Container(), modules=[TransientProviderGatewayModule]
    )

    with TestClient(app):
        assert transient_gateway_lifecycle == ["init"]

    assert transient_gateway_lifecycle == ["init", "destroy"]
